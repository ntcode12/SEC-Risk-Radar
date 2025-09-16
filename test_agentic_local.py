#!/usr/bin/env python3
"""
Test Agentic RAG locally with mock data
"""

import asyncio
import os
from datetime import datetime

# Add the project directory to Python path
import sys
sys.path.append('/Users/nichollastidow/Documents/Coding/integration_project')

from agentic_rag.agents import AgenticRAG, Memory
from agentic_rag.reflection_agent import ReflectionAgent

async def test_agentic_rag():
    """Test the agentic RAG system with mock data"""
    
    print("🤖 Testing Agentic RAG System")
    print("=" * 50)
    
    # Initialize (you'll need an OpenAI API key)
    openai_api_key = os.getenv('OPENAI_API_KEY')
    if not openai_api_key:
        print("❌ No OpenAI API key found. Set OPENAI_API_KEY environment variable.")
        print("For testing, we'll create a mock instance...")
        
        # Create mock AgenticRAG for testing structure
        class MockAgenticRAG:
            def __init__(self):
                from agentic_rag.agents import MemoryManager
                self.memory_manager = MemoryManager()
                self.conversation_history = {}
            
            async def process_query(self, query: str, conversation_id: str):
                # Mock response showing agentic capabilities
                return {
                    "query": query,
                    "answer": f"Mock agentic response for: {query}. This would use memory, tools, and self-healing.",
                    "sources": [],
                    "confidence": 0.8,
                    "memories_used": 3,
                    "self_healed": False
                }
        
        agentic_rag = MockAgenticRAG()
        reflection_agent = None
        
    else:
        # Real instance with OpenAI
        agentic_rag = AgenticRAG(openai_api_key)
        reflection_agent = ReflectionAgent(openai_api_key)
    
    # Test conversation with memory
    conversation_id = "test_conv_001"
    
    print("\n1. Testing Memory Capability:")
    print("-" * 30)
    
    # Add some initial memories
    memory1 = agentic_rag.memory_manager.add_memory(
        content="User is interested in cybersecurity risks",
        context="Previous conversation about technology risks",
        conversation_id=conversation_id,
        memory_type="short_term",
        tags=["cybersecurity", "user_interest"]
    )
    
    memory2 = agentic_rag.memory_manager.add_memory(
        content="User works in financial services",
        context="User mentioned they analyze investment portfolios",
        conversation_id=conversation_id,
        memory_type="long_term",
        tags=["user_profile", "finance"]
    )
    
    print(f"✅ Added memories: {memory1.id[:8]}... and {memory2.id[:8]}...")
    
    # Test memory retrieval
    retrieved_memories = agentic_rag.memory_manager.retrieve_relevant_memories(
        query="cybersecurity", 
        conversation_id=conversation_id
    )
    print(f"✅ Retrieved {len(retrieved_memories)} relevant memories")
    
    print("\n2. Testing Tool Capabilities:")
    print("-" * 30)
    
    # Show available tools
    if hasattr(agentic_rag, 'tools'):
        tools = list(agentic_rag.tools.keys()) if agentic_rag.tools else []
        print(f"✅ Available tools: {', '.join(tools)}")
    else:
        print("✅ Tools would include: vector_search, web_search, database_query")
    
    print("\n3. Testing Query Processing:")
    print("-" * 30)
    
    test_queries = [
        "What cybersecurity risks should I be concerned about?",
        "How do supply chain disruptions affect tech companies?",
        "Can you compare risks between Apple and Microsoft?"
    ]
    
    for i, query in enumerate(test_queries, 1):
        print(f"\n   Query {i}: {query}")
        
        try:
            response = await agentic_rag.process_query(query, conversation_id)
            
            print(f"   ✅ Answer: {response['answer'][:100]}...")
            print(f"   📊 Confidence: {response.get('confidence', 0):.2f}")
            print(f"   🧠 Memories Used: {response.get('memories_used', 0)}")
            print(f"   🔧 Self-Healed: {response.get('self_healed', False)}")
            
        except Exception as e:
            print(f"   ❌ Error: {e}")
    
    print("\n4. Testing Self-Healing (Reflection):")
    print("-" * 30)
    
    if reflection_agent and openai_api_key:
        try:
            from agentic_rag.agents import QueryContext, ToolResult
            
            # Mock a poor quality response for testing reflection
            query_context = QueryContext(
                query="What are the main risks?",
                conversation_id=conversation_id,
                user_intent="general_risk_query",
                confidence=0.3
            )
            
            tool_results = [
                ToolResult(
                    tool_name="vector_search",
                    success=True,
                    data=[],  # Empty results
                    execution_time=0.5,
                    confidence=0.2
                )
            ]
            
            reflection = await reflection_agent.reflect_on_response(
                query_context=query_context,
                tool_results=tool_results,
                generated_response="I couldn't find relevant information."
            )
            
            print(f"   ✅ Quality Score: {reflection.quality_score:.2f}")
            print(f"   🔄 Should Retry: {reflection.should_retry}")
            print(f"   💡 Suggestions: {len(reflection.improvement_suggestions)}")
            print(f"   🎯 Confidence: {reflection.confidence:.2f}")
            
        except Exception as e:
            print(f"   ❌ Reflection error: {e}")
    else:
        print("   ℹ️  Reflection requires OpenAI API key")
    
    print("\n5. Memory Persistence Test:")
    print("-" * 30)
    
    # Test database persistence
    try:
        import sqlite3
        conn = sqlite3.connect("agentic_memory.db")
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM memories")
        memory_count = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(DISTINCT conversation_id) FROM memories")
        conversation_count = cursor.fetchone()[0]
        
        print(f"✅ Persistent memories: {memory_count}")
        print(f"✅ Conversations tracked: {conversation_count}")
        
        conn.close()
        
    except Exception as e:
        print(f"   ❌ Database error: {e}")
    
    print("\n" + "=" * 50)
    print("🎉 Agentic RAG Testing Complete!")
    
    if not openai_api_key:
        print("\n💡 To test with real AI capabilities:")
        print("   export OPENAI_API_KEY='your-key-here'")
        print("   python test_agentic_local.py")

if __name__ == "__main__":
    asyncio.run(test_agentic_rag())
