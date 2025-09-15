from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import asyncio
import logging
from datetime import datetime
import uuid

from .agents import AgenticRAG, QueryContext
from .reflection_agent import ReflectionAgent

logger = logging.getLogger(__name__)

# Pydantic models for API
class AgenticQueryRequest(BaseModel):
    query: str = Field(..., description="The user's query")
    conversation_id: Optional[str] = Field(None, description="Conversation ID for memory continuity")
    enable_reflection: Optional[bool] = Field(True, description="Enable self-healing reflection")
    max_iterations: Optional[int] = Field(2, description="Maximum self-healing iterations")
    user_feedback: Optional[str] = Field(None, description="Optional user feedback on previous response")

class AgenticQueryResponse(BaseModel):
    query: str
    answer: str
    conversation_id: str
    confidence: float
    sources: List[Dict[str, Any]]
    memories_used: int
    self_healed: bool
    reflection_quality_score: Optional[float] = None
    processing_time: float
    iterations_performed: int

class MemoryEntry(BaseModel):
    id: str
    content: str
    context: str
    timestamp: str
    memory_type: str
    tags: List[str]

class SystemInsights(BaseModel):
    total_conversations: int
    avg_quality_score: float
    self_healing_rate: float
    memory_efficiency: Dict[str, Any]
    reflection_insights: Dict[str, Any]

class AgenticRAGService:
    """Service class to manage agentic RAG instances"""
    
    def __init__(self, openai_api_key: str):
        self.agentic_rag = AgenticRAG(openai_api_key)
        self.reflection_agent = ReflectionAgent(openai_api_key)
        self.active_conversations: Dict[str, Dict] = {}
        
    async def process_agentic_query(self, request: AgenticQueryRequest) -> AgenticQueryResponse:
        """Process a query with full agentic capabilities"""
        
        start_time = datetime.now()
        conversation_id = request.conversation_id or str(uuid.uuid4())
        iterations_performed = 0
        
        try:
            # Initial query processing
            response = await self.agentic_rag.process_query(request.query, conversation_id)
            iterations_performed = 1
            
            reflection_quality_score = None
            
            # Reflection and self-healing if enabled
            if request.enable_reflection and iterations_performed < request.max_iterations:
                
                # Create query context for reflection
                query_context = QueryContext(
                    query=request.query,
                    conversation_id=conversation_id,
                    user_intent=response.get('intent', ''),
                    confidence=response.get('confidence', 0.0)
                )
                
                # Perform reflection
                reflection_result = await self.reflection_agent.reflect_on_response(
                    query_context=query_context,
                    tool_results=response.get('sources', []),
                    generated_response=response['answer'],
                    user_feedback=request.user_feedback
                )
                
                reflection_quality_score = reflection_result.quality_score
                
                # Self-heal if quality is low and we haven't exceeded max iterations
                if (reflection_result.should_retry and 
                    reflection_result.quality_score < 0.7 and 
                    iterations_performed < request.max_iterations):
                    
                    logger.info(f"Self-healing triggered for conversation {conversation_id}")
                    
                    # Get improvement suggestions
                    improvements = await self.reflection_agent.suggest_improvements(
                        query_context, reflection_result
                    )
                    
                    # Retry with improvements
                    if improvements.get('query_reformulation'):
                        retry_response = await self.agentic_rag.process_query(
                            improvements['query_reformulation'], 
                            conversation_id
                        )
                        
                        # Use better response if quality improved
                        if retry_response.get('confidence', 0) > response.get('confidence', 0):
                            response = retry_response
                            response['self_healed'] = True
                        
                        iterations_performed += 1
            
            # Track conversation
            self._track_conversation(conversation_id, request, response, reflection_quality_score)
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            return AgenticQueryResponse(
                query=request.query,
                answer=response['answer'],
                conversation_id=conversation_id,
                confidence=response.get('confidence', 0.0),
                sources=response.get('sources', []),
                memories_used=response.get('memories_used', 0),
                self_healed=response.get('self_healed', False),
                reflection_quality_score=reflection_quality_score,
                processing_time=processing_time,
                iterations_performed=iterations_performed
            )
            
        except Exception as e:
            logger.error(f"Agentic query processing failed: {e}")
            processing_time = (datetime.now() - start_time).total_seconds()
            
            return AgenticQueryResponse(
                query=request.query,
                answer=f"I apologize, but I encountered an error: {str(e)}",
                conversation_id=conversation_id,
                confidence=0.0,
                sources=[],
                memories_used=0,
                self_healed=False,
                processing_time=processing_time,
                iterations_performed=iterations_performed
            )
    
    def _track_conversation(self, conversation_id: str, request: AgenticQueryRequest, 
                          response: Dict[str, Any], reflection_score: Optional[float]):
        """Track conversation for analytics"""
        
        if conversation_id not in self.active_conversations:
            self.active_conversations[conversation_id] = {
                "started": datetime.now().isoformat(),
                "queries": [],
                "avg_confidence": 0.0,
                "self_healing_count": 0
            }
        
        conversation = self.active_conversations[conversation_id]
        conversation["queries"].append({
            "query": request.query,
            "confidence": response.get('confidence', 0.0),
            "self_healed": response.get('self_healed', False),
            "reflection_score": reflection_score,
            "timestamp": datetime.now().isoformat()
        })
        
        # Update averages
        confidences = [q["confidence"] for q in conversation["queries"]]
        conversation["avg_confidence"] = sum(confidences) / len(confidences)
        
        if response.get('self_healed', False):
            conversation["self_healing_count"] += 1
    
    async def get_conversation_memories(self, conversation_id: str, limit: int = 20) -> List[MemoryEntry]:
        """Get memories for a specific conversation"""
        
        try:
            memories = self.agentic_rag.memory_manager.retrieve_relevant_memories(
                "", conversation_id, limit
            )
            
            return [
                MemoryEntry(
                    id=memory.id,
                    content=memory.content,
                    context=memory.context,
                    timestamp=memory.timestamp.isoformat(),
                    memory_type=memory.memory_type,
                    tags=memory.tags
                )
                for memory in memories
            ]
            
        except Exception as e:
            logger.error(f"Failed to retrieve memories: {e}")
            return []
    
    async def get_system_insights(self) -> SystemInsights:
        """Get system performance insights"""
        
        try:
            total_conversations = len(self.active_conversations)
            
            # Calculate averages
            all_confidences = []
            self_healing_count = 0
            total_queries = 0
            
            for conv in self.active_conversations.values():
                for query in conv["queries"]:
                    all_confidences.append(query["confidence"])
                    if query["self_healed"]:
                        self_healing_count += 1
                    total_queries += 1
            
            avg_quality_score = sum(all_confidences) / len(all_confidences) if all_confidences else 0.0
            self_healing_rate = self_healing_count / total_queries if total_queries > 0 else 0.0
            
            # Memory efficiency metrics
            memory_efficiency = {
                "total_short_term": len(self.agentic_rag.memory_manager.short_term_memory),
                "conversations_cached": len(self.agentic_rag.memory_manager.conversation_cache),
                "avg_memories_per_conversation": (
                    sum(len(memories) for memories in 
                        self.agentic_rag.memory_manager.conversation_cache.values()) /
                    len(self.agentic_rag.memory_manager.conversation_cache)
                ) if self.agentic_rag.memory_manager.conversation_cache else 0
            }
            
            # Reflection insights
            reflection_insights = self.reflection_agent.get_reflection_insights()
            
            return SystemInsights(
                total_conversations=total_conversations,
                avg_quality_score=avg_quality_score,
                self_healing_rate=self_healing_rate,
                memory_efficiency=memory_efficiency,
                reflection_insights=reflection_insights
            )
            
        except Exception as e:
            logger.error(f"Failed to get system insights: {e}")
            return SystemInsights(
                total_conversations=0,
                avg_quality_score=0.0,
                self_healing_rate=0.0,
                memory_efficiency={},
                reflection_insights={}
            )

# FastAPI Router
def create_agentic_rag_router(openai_api_key: str) -> APIRouter:
    """Create FastAPI router for agentic RAG endpoints"""
    
    router = APIRouter(prefix="/agentic", tags=["Agentic RAG"])
    agentic_service = AgenticRAGService(openai_api_key)
    
    @router.post("/query", response_model=AgenticQueryResponse)
    async def agentic_query(request: AgenticQueryRequest):
        """
        Process a query with agentic RAG capabilities including memory, tools, and self-healing
        """
        try:
            return await agentic_service.process_agentic_query(request)
        except Exception as e:
            logger.error(f"Agentic query endpoint failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.get("/conversation/{conversation_id}/memories", response_model=List[MemoryEntry])
    async def get_conversation_memories(conversation_id: str, limit: int = 20):
        """
        Get memories for a specific conversation
        """
        try:
            return await agentic_service.get_conversation_memories(conversation_id, limit)
        except Exception as e:
            logger.error(f"Memory retrieval failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.get("/insights", response_model=SystemInsights)
    async def get_system_insights():
        """
        Get system performance insights and analytics
        """
        try:
            return await agentic_service.get_system_insights()
        except Exception as e:
            logger.error(f"Insights retrieval failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.post("/conversation/{conversation_id}/feedback")
    async def submit_feedback(conversation_id: str, feedback: Dict[str, Any]):
        """
        Submit user feedback for improving the system
        """
        try:
            # Store feedback for learning (implementation depends on your needs)
            logger.info(f"Received feedback for conversation {conversation_id}: {feedback}")
            return {"message": "Feedback received", "conversation_id": conversation_id}
        except Exception as e:
            logger.error(f"Feedback submission failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    @router.delete("/conversation/{conversation_id}/memory")
    async def clear_conversation_memory(conversation_id: str):
        """
        Clear memory for a specific conversation
        """
        try:
            # Clear conversation from cache
            if conversation_id in agentic_service.agentic_rag.memory_manager.conversation_cache:
                del agentic_service.agentic_rag.memory_manager.conversation_cache[conversation_id]
            
            # Clear from conversation history
            if conversation_id in agentic_service.agentic_rag.conversation_history:
                del agentic_service.agentic_rag.conversation_history[conversation_id]
            
            return {"message": "Conversation memory cleared", "conversation_id": conversation_id}
        except Exception as e:
            logger.error(f"Memory clearing failed: {e}")
            raise HTTPException(status_code=500, detail=str(e))
    
    return router

# Integration helper for existing FastAPI app
def integrate_agentic_rag(app, openai_api_key: str):
    """
    Helper function to integrate agentic RAG into existing FastAPI app
    """
    agentic_router = create_agentic_rag_router(openai_api_key)
    app.include_router(agentic_router)
    
    logger.info("Agentic RAG endpoints integrated successfully")
    
    return app