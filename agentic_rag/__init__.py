# Agentic RAG System
# A sophisticated RAG system with memory, tools, and self-healing capabilities

from .agents import AgenticRAG, MemoryManager, BaseTool, VectorSearchTool, WebSearchTool, DatabaseQueryTool
from .reflection_agent import ReflectionAgent, ReflectionResult
from .api_integration import AgenticRAGService, create_agentic_rag_router, integrate_agentic_rag

__all__ = [
    'AgenticRAG',
    'MemoryManager', 
    'BaseTool',
    'VectorSearchTool',
    'WebSearchTool', 
    'DatabaseQueryTool',
    'ReflectionAgent',
    'ReflectionResult',
    'AgenticRAGService',
    'create_agentic_rag_router',
    'integrate_agentic_rag'
]

__version__ = "1.0.0"