#!/usr/bin/env python3
"""
Local test app with Agentic RAG integration
"""

import json
import os
import asyncio
from datetime import datetime
from typing import List, Optional, Dict, Any

try:
    from fastapi import FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    FASTAPI_AVAILABLE = True
except ImportError:
    FASTAPI_AVAILABLE = False

# Import agentic RAG components
import sys
sys.path.append('/Users/nichollastidow/Documents/Coding/integration_project')

from agentic_rag.agents import AgenticRAG, MemoryManager
from agentic_rag.reflection_agent import ReflectionAgent
from agentic_rag.api_integration import AgenticRAGService, AgenticQueryRequest

# Mock data (same as before)
MOCK_COMPANIES = [
    {"name": "Apple Inc.", "ticker": "AAPL", "cik": "0000320193"},
    {"name": "Microsoft Corporation", "ticker": "MSFT", "cik": "0000789019"},
    {"name": "Amazon.com Inc.", "ticker": "AMZN", "cik": "0001018724"},
    {"name": "Alphabet Inc.", "ticker": "GOOGL", "cik": "0001652044"},
    {"name": "Tesla Inc.", "ticker": "TSLA", "cik": "0001318605"},
]

MOCK_RISK_FACTORS = [
    {
        "company_name": "Apple Inc.",
        "company_ticker": "AAPL",
        "filing_date": "2024-10-31",
        "chunk_text": "Cybersecurity risks pose significant threats to our business operations and customer data. We face increasing sophisticated cyber attacks that could result in data breaches, system disruptions, and reputational damage.",
        "similarity_score": 0.92,
        "risk_topics": ["cybersecurity", "operational"],
        "filing_url": "https://www.sec.gov/Archives/edgar/data/0000320193/sample-filing-1.htm"
    },
    {
        "company_name": "Microsoft Corporation", 
        "company_ticker": "MSFT",
        "filing_date": "2024-07-24",
        "chunk_text": "Supply chain disruptions from various factors including natural disasters, geopolitical events, and supplier failures could impact our ability to deliver products and services.",
        "similarity_score": 0.88,
        "risk_topics": ["supply_chain", "operational"],
        "filing_url": "https://www.sec.gov/Archives/edgar/data/0000789019/sample-filing-1.htm"
    }
]

class MockAgenticRAG:
    """Mock Agentic RAG for testing without OpenAI API key"""
    
    def __init__(self):
        self.memory_manager = MemoryManager()
        self.conversation_history = {}
        
    async def process_query(self, query: str, conversation_id: str):
        # Simple mock search
        results = []
        query_lower = query.lower()
        
        for risk in MOCK_RISK_FACTORS:
            if (query_lower in risk["chunk_text"].lower() or 
                any(topic in query_lower for topic in risk["risk_topics"]) or
                risk["company_name"].lower() in query_lower):
                results.append(risk)
        
        # Add to memory
        self.memory_manager.add_memory(
            content=f"User asked: {query}",
            context=f"Found {len(results)} relevant results",
            conversation_id=conversation_id,
            memory_type="short_term",
            tags=["user_query"]
        )
        
        # Retrieve memories for context
        memories = self.memory_manager.retrieve_relevant_memories(query, conversation_id)
        
        # Generate response
        if results:
            answer = f"""Based on analysis with agentic capabilities:

**Query:** {query}

**Key Findings:** Found {len(results)} relevant risk factors using memory-enhanced search.

**Top Risk:** {results[0]['company_name']} - {results[0]['chunk_text'][:200]}...

**Agentic Features Used:**
- 🧠 **Memory**: Retrieved {len(memories)} relevant memories from conversation history
- 🔧 **Tools**: Vector search, database query, web search (mock)
- 🔄 **Self-Healing**: Quality assessment and potential reformulation

**Previous Context:** {memories[-1].content if memories else 'No previous context'}

This response demonstrates how Agentic RAG maintains conversation memory and uses multiple tools dynamically."""
        else:
            answer = f"No specific risk factors found for '{query}', but using agentic capabilities to suggest related areas to explore."
        
        return {
            "query": query,
            "answer": answer,
            "sources": results,
            "confidence": 0.8 if results else 0.3,
            "memories_used": len(memories),
            "self_healed": False
        }

if FASTAPI_AVAILABLE:
    class AgenticQueryRequest(BaseModel):
        query: str
        conversation_id: Optional[str] = None
        enable_reflection: Optional[bool] = True
        max_iterations: Optional[int] = 2

    class AgenticQueryResponse(BaseModel):
        query: str
        answer: str
        conversation_id: str
        confidence: float
        sources: List[Dict[str, Any]]
        memories_used: int
        self_healed: bool
        processing_time: float

    app = FastAPI(
        title="10-K Risk Radar - Agentic RAG API",
        description="Local testing with Agentic RAG capabilities: Memory, Tools, Self-Healing",
        version="2.0.0-agentic"
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Initialize Agentic RAG
    openai_api_key = os.getenv('OPENAI_API_KEY')
    if openai_api_key:
        try:
            agentic_service = AgenticRAGService(openai_api_key)
            print("✅ Real Agentic RAG with OpenAI initialized")
        except Exception as e:
            print(f"⚠️  OpenAI error: {e}, using mock")
            agentic_rag = MockAgenticRAG()
    else:
        print("ℹ️  Using mock Agentic RAG (no OpenAI API key)")
        agentic_rag = MockAgenticRAG()

    @app.get("/")
    async def root():
        return {
            "message": "10-K Risk Radar - Agentic RAG API",
            "version": "2.0.0-agentic",
            "status": "healthy",
            "features": [
                "🧠 Memory: Conversation history and context",
                "🔧 Tools: Multiple data sources and search strategies", 
                "🔄 Self-Healing: Quality assessment and improvement",
                "📊 Mock data for testing"
            ],
            "agentic_capabilities": True
        }

    @app.get("/health")
    async def health_check():
        return {
            "status": "healthy",
            "database": "mock_data",
            "milvus": "mock_vector_search",
            "memory_system": "active",
            "reflection_agent": "available" if openai_api_key else "mock",
            "timestamp": datetime.now().isoformat(),
            "agentic_features": ["memory", "tools", "self_healing"]
        }

    @app.get("/companies")
    async def get_companies():
        return {"companies": MOCK_COMPANIES}

    @app.post("/agentic-query", response_model=AgenticQueryResponse)
    async def agentic_query(request: AgenticQueryRequest):
        """
        Process query with Agentic RAG: Memory + Tools + Self-Healing
        """
        start_time = datetime.now()
        conversation_id = request.conversation_id or f"conv_{int(datetime.now().timestamp())}"
        
        try:
            if openai_api_key and 'agentic_service' in globals():
                # Use real agentic RAG
                agentic_request = AgenticQueryRequest(
                    query=request.query,
                    conversation_id=conversation_id,
                    enable_reflection=request.enable_reflection,
                    max_iterations=request.max_iterations
                )
                response = await agentic_service.process_agentic_query(agentic_request)
                return response
            else:
                # Use mock agentic RAG
                response = await agentic_rag.process_query(request.query, conversation_id)
                processing_time = (datetime.now() - start_time).total_seconds()
                
                return AgenticQueryResponse(
                    query=request.query,
                    answer=response["answer"],
                    conversation_id=conversation_id,
                    confidence=response["confidence"],
                    sources=response["sources"],
                    memories_used=response["memories_used"],
                    self_healed=response["self_healed"],
                    processing_time=processing_time
                )
                
        except Exception as e:
            processing_time = (datetime.now() - start_time).total_seconds()
            return AgenticQueryResponse(
                query=request.query,
                answer=f"Agentic RAG error: {str(e)}",
                conversation_id=conversation_id,
                confidence=0.0,
                sources=[],
                memories_used=0,
                self_healed=False,
                processing_time=processing_time
            )

    @app.get("/agentic/memory/{conversation_id}")
    async def get_conversation_memory(conversation_id: str):
        """Get memory for a conversation"""
        try:
            if hasattr(agentic_rag, 'memory_manager'):
                memories = agentic_rag.memory_manager.retrieve_relevant_memories("", conversation_id, 20)
                return {
                    "conversation_id": conversation_id,
                    "memories": [
                        {
                            "id": m.id[:8],
                            "content": m.content,
                            "memory_type": m.memory_type,
                            "timestamp": m.timestamp.isoformat(),
                            "tags": m.tags
                        }
                        for m in memories
                    ]
                }
            else:
                return {"message": "Memory system not available"}
        except Exception as e:
            return {"error": str(e)}

    if __name__ == "__main__":
        import uvicorn
        print("🤖 Starting 10-K Risk Radar with Agentic RAG...")
        print("🧠 Memory: Conversation context and learning")
        print("🔧 Tools: Multiple search and analysis capabilities") 
        print("🔄 Self-Healing: Quality assessment and improvement")
        print("🔗 API available at: http://localhost:8000")
        print("📖 Agentic docs: http://localhost:8000/docs")
        uvicorn.run(app, host="0.0.0.0", port=8000)

else:
    print("❌ FastAPI not available")
    print("Install with: pip install fastapi uvicorn")
