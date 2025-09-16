import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from abc import ABC, abstractmethod
import openai
from openai import OpenAI
import sqlite3
import hashlib

logger = logging.getLogger(__name__)

@dataclass
class Memory:
    """Represents a memory entry with context and metadata"""
    id: str
    content: str
    context: str
    timestamp: datetime
    relevance_score: float = 0.0
    memory_type: str = "short_term"  # short_term, long_term, semantic
    tags: List[str] = None
    
    def __post_init__(self):
        if self.tags is None:
            self.tags = []

@dataclass
class QueryContext:
    """Represents the context of a user query"""
    query: str
    conversation_id: str
    user_intent: str = ""
    extracted_entities: Dict[str, Any] = None
    confidence: float = 0.0
    
    def __post_init__(self):
        if self.extracted_entities is None:
            self.extracted_entities = {}

@dataclass
class ToolResult:
    """Represents the result of a tool execution"""
    tool_name: str
    success: bool
    data: Any
    execution_time: float
    error_message: str = ""
    confidence: float = 0.0

class MemoryManager:
    """Manages short-term and long-term memory for the agentic RAG system"""
    
    def __init__(self, db_path: str = "agentic_memory.db"):
        self.db_path = db_path
        self.short_term_memory: List[Memory] = []
        self.conversation_cache: Dict[str, List[Memory]] = {}
        self._init_db()
    
    def _init_db(self):
        """Initialize SQLite database for persistent memory"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                context TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                relevance_score REAL,
                memory_type TEXT,
                tags TEXT,
                conversation_id TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_conversation_id ON memories(conversation_id)
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_timestamp ON memories(timestamp)
        ''')
        
        conn.commit()
        conn.close()
    
    def add_memory(self, content: str, context: str, conversation_id: str, 
                   memory_type: str = "short_term", tags: List[str] = None) -> Memory:
        """Add a new memory entry"""
        memory_id = hashlib.md5(f"{content}{context}{datetime.now().isoformat()}".encode()).hexdigest()
        
        memory = Memory(
            id=memory_id,
            content=content,
            context=context,
            timestamp=datetime.now(),
            memory_type=memory_type,
            tags=tags or []
        )
        
        # Add to short-term memory
        self.short_term_memory.append(memory)
        
        # Add to conversation cache
        if conversation_id not in self.conversation_cache:
            self.conversation_cache[conversation_id] = []
        self.conversation_cache[conversation_id].append(memory)
        
        # Persist important memories
        if memory_type == "long_term" or len(self.short_term_memory) > 50:
            self._persist_memory(memory, conversation_id)
        
        # Cleanup old short-term memories
        self._cleanup_short_term()
        
        return memory
    
    def _persist_memory(self, memory: Memory, conversation_id: str):
        """Persist memory to database"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR REPLACE INTO memories 
            (id, content, context, timestamp, relevance_score, memory_type, tags, conversation_id)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            memory.id,
            memory.content,
            memory.context,
            memory.timestamp.isoformat(),
            memory.relevance_score,
            memory.memory_type,
            json.dumps(memory.tags),
            conversation_id
        ))
        
        conn.commit()
        conn.close()
    
    def _cleanup_short_term(self):
        """Remove old short-term memories"""
        cutoff_time = datetime.now() - timedelta(hours=2)
        self.short_term_memory = [
            m for m in self.short_term_memory 
            if m.timestamp > cutoff_time or m.memory_type != "short_term"
        ]
    
    def retrieve_relevant_memories(self, query: str, conversation_id: str, 
                                 limit: int = 10) -> List[Memory]:
        """Retrieve relevant memories for a query"""
        relevant_memories = []
        
        # Get recent conversation memories
        recent_memories = self.conversation_cache.get(conversation_id, [])[-5:]
        relevant_memories.extend(recent_memories)
        
        # Get semantic memories from database
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM memories 
            WHERE conversation_id = ? OR memory_type = 'semantic'
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (conversation_id, limit))
        
        for row in cursor.fetchall():
            memory = Memory(
                id=row[0],
                content=row[1],
                context=row[2],
                timestamp=datetime.fromisoformat(row[3]),
                relevance_score=row[4] or 0.0,
                memory_type=row[5],
                tags=json.loads(row[6]) if row[6] else []
            )
            relevant_memories.append(memory)
        
        conn.close()
        
        # Remove duplicates and sort by relevance
        unique_memories = {m.id: m for m in relevant_memories}
        return list(unique_memories.values())[:limit]

class BaseTool(ABC):
    """Base class for agentic RAG tools"""
    
    @abstractmethod
    async def execute(self, query: str, context: Dict[str, Any]) -> ToolResult:
        """Execute the tool with given query and context"""
        pass
    
    @property
    @abstractmethod
    def name(self) -> str:
        """Return tool name"""
        pass
    
    @property
    @abstractmethod
    def description(self) -> str:
        """Return tool description"""
        pass

class VectorSearchTool(BaseTool):
    """Tool for vector database search"""
    
    def __init__(self, search_function):
        self.search_function = search_function
    
    async def execute(self, query: str, context: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        try:
            # Use existing vector search from main.py
            from api.main import generate_embedding, search_milvus, enrich_results
            
            query_embedding = generate_embedding(query)
            search_results = search_milvus(
                query_embedding, 
                context.get('max_results', 10),
                context.get('company_filter'),
                context.get('date_filter'),
                context.get('risk_topic_filter')
            )
            enriched_results = enrich_results(search_results)
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            return ToolResult(
                tool_name=self.name,
                success=True,
                data=enriched_results,
                execution_time=execution_time,
                confidence=0.8
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            return ToolResult(
                tool_name=self.name,
                success=False,
                data=None,
                execution_time=execution_time,
                error_message=str(e),
                confidence=0.0
            )
    
    @property
    def name(self) -> str:
        return "vector_search"
    
    @property
    def description(self) -> str:
        return "Search for relevant risk factors using vector similarity"

class WebSearchTool(BaseTool):
    """Tool for web search to find real-world context about risks"""
    
    async def execute(self, query: str, context: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        try:
            import requests
            from bs4 import BeautifulSoup
            import re
            
            # Build specific search query based on context
            search_query = self._build_contextual_search(query, context)
            
            # Use DuckDuckGo instant answers API (no API key required)
            ddg_url = "https://api.duckduckgo.com/"
            params = {
                'q': search_query,
                'format': 'json',
                'no_html': '1',
                'skip_disambig': '1'
            }
            
            response = requests.get(ddg_url, params=params, timeout=10)
            data = response.json()
            
            results = []
            
            # Process DuckDuckGo results
            if data.get('Abstract'):
                results.append({
                    "title": data.get('AbstractSource', 'DuckDuckGo'),
                    "url": data.get('AbstractURL', ''),
                    "snippet": data.get('Abstract', ''),
                    "relevance": 0.9,
                    "type": "abstract"
                })
            
            # Add related topics
            for topic in data.get('RelatedTopics', [])[:3]:
                if isinstance(topic, dict) and 'Text' in topic:
                    results.append({
                        "title": topic.get('FirstURL', '').split('/')[-1].replace('_', ' '),
                        "url": topic.get('FirstURL', ''),
                        "snippet": topic.get('Text', ''),
                        "relevance": 0.7,
                        "type": "related"
                    })
            
            # If no good results, try a news search approach
            if not results:
                news_query = f"{search_query} news regulation law"
                news_params = {
                    'q': news_query,
                    'format': 'json',
                    'no_html': '1'
                }
                
                news_response = requests.get(ddg_url, params=news_params, timeout=10)
                news_data = news_response.json()
                
                if news_data.get('Abstract'):
                    results.append({
                        "title": "Recent News",
                        "url": news_data.get('AbstractURL', ''),
                        "snippet": news_data.get('Abstract', ''),
                        "relevance": 0.8,
                        "type": "news"
                    })
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            return ToolResult(
                tool_name=self.name,
                success=len(results) > 0,
                data=results,
                execution_time=execution_time,
                confidence=0.8 if results else 0.2
            )
            
        except Exception as e:
            # Fallback to basic contextual information
            execution_time = (datetime.now() - start_time).total_seconds()
            fallback_results = self._generate_fallback_context(query, context)
            
            return ToolResult(
                tool_name=self.name,
                success=len(fallback_results) > 0,
                data=fallback_results,
                execution_time=execution_time,
                error_message=str(e),
                confidence=0.3
            )
    
    def _build_contextual_search(self, query: str, context: Dict[str, Any]) -> str:
        """Build a specific search query based on the risk context"""
        
        companies = context.get('companies', [])
        risk_topics = context.get('risk_topics', [])
        
        # Start with the base query
        search_terms = [query]
        
        # Add company context
        if companies:
            search_terms.extend(companies)
        
        # Add specific regulatory/law terms based on risk type
        if any(term in query.lower() for term in ['regulatory', 'regulation', 'compliance']):
            search_terms.extend(['law', 'regulation', 'act', 'bill', 'policy'])
        
        if any(term in query.lower() for term in ['climate', 'environment']):
            search_terms.extend(['climate law', 'environmental regulation', 'carbon tax', 'emissions'])
        
        if any(term in query.lower() for term in ['cyber', 'security', 'data']):
            search_terms.extend(['cybersecurity law', 'data protection', 'privacy regulation', 'GDPR'])
        
        if any(term in query.lower() for term in ['supply chain', 'trade']):
            search_terms.extend(['trade war', 'tariff', 'supply chain law'])
        
        if any(term in query.lower() for term in ['financial', 'market']):
            search_terms.extend(['financial regulation', 'banking law', 'securities'])
        
        # Add recent timeframe
        search_terms.extend(['2024', '2025', 'recent'])
        
        return ' '.join(search_terms[:8])  # Limit to avoid too long queries
    
    def _generate_fallback_context(self, query: str, context: Dict[str, Any]) -> List[Dict]:
        """Generate contextual information when web search fails"""
        
        fallback_results = []
        
        # Regulatory context
        if 'regulatory' in query.lower() or 'regulation' in query.lower():
            if 'climate' in query.lower() or 'environment' in query.lower():
                fallback_results.append({
                    "title": "Climate Regulations",
                    "url": "",
                    "snippet": "Companies face increasing climate regulations including carbon pricing, emissions reporting requirements, and transition risk disclosures under frameworks like TCFD.",
                    "relevance": 0.8,
                    "type": "context"
                })
            
            if 'cyber' in query.lower() or 'data' in query.lower():
                fallback_results.append({
                    "title": "Data Protection Laws",
                    "url": "",
                    "snippet": "Global data protection regulations like GDPR, CCPA, and emerging privacy laws require companies to implement strict data handling and breach notification procedures.",
                    "relevance": 0.8,
                    "type": "context"
                })
            
            if 'financial' in query.lower():
                fallback_results.append({
                    "title": "Financial Regulations",
                    "url": "",
                    "snippet": "Recent financial regulations include Basel III banking requirements, increased capital adequacy ratios, and enhanced stress testing mandates.",
                    "relevance": 0.8,
                    "type": "context"
                })
        
        # Supply chain context
        if 'supply chain' in query.lower():
            fallback_results.append({
                "title": "Supply Chain Disruptions",
                "url": "",
                "snippet": "Global supply chains face disruptions from geopolitical tensions, trade policy changes, and increased due diligence requirements for supplier relationships.",
                "relevance": 0.7,
                "type": "context"
            })
        
        return fallback_results
    
    @property
    def name(self) -> str:
        return "web_search"
    
    @property
    def description(self) -> str:
        return "Search for real-world context and specific regulations/laws related to risks"

class DatabaseQueryTool(BaseTool):
    """Tool for direct database queries"""
    
    async def execute(self, query: str, context: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        try:
            from api.main import get_db_connection
            
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Safe query execution based on context
            if context.get('query_type') == 'companies':
                cursor.execute("SELECT DISTINCT company_name, company_ticker FROM filings ORDER BY company_name")
            elif context.get('query_type') == 'stats':
                cursor.execute("SELECT COUNT(*) as total, COUNT(DISTINCT company_name) as companies FROM filings")
            else:
                # Default safe query
                cursor.execute("SELECT COUNT(*) FROM filings WHERE company_name ILIKE %s", (f"%{query}%",))
            
            results = cursor.fetchall()
            cursor.close()
            conn.close()
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            return ToolResult(
                tool_name=self.name,
                success=True,
                data=results,
                execution_time=execution_time,
                confidence=0.9
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            return ToolResult(
                tool_name=self.name,
                success=False,
                data=None,
                execution_time=execution_time,
                error_message=str(e),
                confidence=0.0
            )
    
    @property
    def name(self) -> str:
        return "database_query"
    
    @property
    def description(self) -> str:
        return "Query the database for specific information"

class RiskResearchTool(BaseTool):
    """Specialized tool for researching underlying causes of risks"""
    
    async def execute(self, query: str, context: Dict[str, Any]) -> ToolResult:
        start_time = datetime.now()
        
        try:
            # Extract companies and risk factors from context
            companies = context.get('companies', [])
            risk_factors = context.get('risk_factors', [])
            
            research_results = []
            
            # Research each risk factor for underlying causes
            for risk_text in risk_factors[:2]:  # Limit to top 2 for performance
                research = await self._research_risk_causes(risk_text, companies, query)
                if research:
                    research_results.extend(research)
            
            execution_time = (datetime.now() - start_time).total_seconds()
            
            return ToolResult(
                tool_name=self.name,
                success=len(research_results) > 0,
                data=research_results,
                execution_time=execution_time,
                confidence=0.7 if research_results else 0.2
            )
            
        except Exception as e:
            execution_time = (datetime.now() - start_time).total_seconds()
            return ToolResult(
                tool_name=self.name,
                success=False,
                data=[],
                execution_time=execution_time,
                error_message=str(e),
                confidence=0.0
            )
    
    async def _research_risk_causes(self, risk_text: str, companies: List[str], original_query: str) -> List[Dict]:
        """Research the underlying causes of a specific risk"""
        
        research_results = []
        
        # Identify risk categories and build targeted research queries
        risk_lower = risk_text.lower()
        
        # Climate/Environmental risks
        if any(term in risk_lower for term in ['climate', 'environment', 'carbon', 'emission', 'sustainability']):
            for company in companies:
                research_query = f"{company} climate regulation environmental law carbon tax 2024"
                result = await self._search_for_specific_causes(research_query, "climate_regulation")
                if result:
                    research_results.append(result)
        
        # Regulatory/Compliance risks
        if any(term in risk_lower for term in ['regulat', 'compliance', 'government', 'policy', 'law']):
            for company in companies:
                # Look for specific regulations affecting this company
                research_query = f"{company} new regulation law policy 2024 compliance"
                result = await self._search_for_specific_causes(research_query, "regulatory_change")
                if result:
                    research_results.append(result)
        
        # Cybersecurity risks
        if any(term in risk_lower for term in ['cyber', 'security', 'breach', 'data protection', 'privacy']):
            for company in companies:
                research_query = f"{company} cybersecurity law data protection GDPR CCPA privacy regulation"
                result = await self._search_for_specific_causes(research_query, "cybersecurity_law")
                if result:
                    research_results.append(result)
        
        # Supply chain risks
        if any(term in risk_lower for term in ['supply', 'chain', 'supplier', 'logistics']):
            for company in companies:
                research_query = f"{company} supply chain disruption trade war tariff geopolitical"
                result = await self._search_for_specific_causes(research_query, "supply_chain_disruption")
                if result:
                    research_results.append(result)
        
        # Financial/Market risks
        if any(term in risk_lower for term in ['financial', 'market', 'economic', 'inflation', 'interest']):
            research_query = f"financial regulation banking law interest rates inflation 2024 {' '.join(companies)}"
            result = await self._search_for_specific_causes(research_query, "financial_regulation")
            if result:
                research_results.append(result)
        
        return research_results
    
    async def _search_for_specific_causes(self, search_query: str, risk_category: str) -> Dict:
        """Search for specific causes and return formatted result"""
        
        try:
            import requests
            
            # Use DuckDuckGo for real-time research
            ddg_url = "https://api.duckduckgo.com/"
            params = {
                'q': search_query,
                'format': 'json',
                'no_html': '1',
                'skip_disambig': '1'
            }
            
            response = requests.get(ddg_url, params=params, timeout=8)
            data = response.json()
            
            # Extract the most relevant information
            if data.get('Abstract'):
                return {
                    "category": risk_category,
                    "cause": data.get('Abstract', ''),
                    "source": data.get('AbstractSource', 'Research'),
                    "url": data.get('AbstractURL', ''),
                    "query": search_query,
                    "confidence": 0.8
                }
            
            # Check related topics for specific regulations/laws
            for topic in data.get('RelatedTopics', [])[:2]:
                if isinstance(topic, dict) and 'Text' in topic:
                    text = topic.get('Text', '')
                    if any(term in text.lower() for term in ['act', 'law', 'regulation', 'bill', 'directive']):
                        return {
                            "category": risk_category,
                            "cause": text,
                            "source": "Related Research",
                            "url": topic.get('FirstURL', ''),
                            "query": search_query,
                            "confidence": 0.6
                        }
            
        except Exception as e:
            logger.error(f"Research search failed: {e}")
        
        # Fallback to knowledge-based causes
        return self._get_fallback_causes(risk_category, search_query)
    
    def _get_fallback_causes(self, risk_category: str, search_query: str) -> Dict:
        """Provide fallback causes when search fails"""
        
        fallback_causes = {
            "climate_regulation": {
                "cause": "New climate disclosure regulations including SEC climate risk rules, EU Corporate Sustainability Reporting Directive (CSRD), and carbon border adjustment mechanisms require companies to report scope 1, 2, and 3 emissions.",
                "source": "Regulatory Knowledge Base",
                "confidence": 0.5
            },
            "cybersecurity_law": {
                "cause": "Enhanced cybersecurity regulations including SEC cybersecurity disclosure rules, NIS2 Directive in EU, and state-level breach notification laws require faster incident reporting and stronger security controls.",
                "source": "Cybersecurity Regulatory Updates",
                "confidence": 0.5
            },
            "regulatory_change": {
                "cause": "Evolving regulatory landscape includes increased ESG reporting requirements, enhanced due diligence laws, and stricter compliance monitoring across multiple jurisdictions.",
                "source": "Regulatory Trends Analysis",
                "confidence": 0.4
            },
            "supply_chain_disruption": {
                "cause": "Geopolitical tensions, trade policy changes, and supply chain due diligence laws like the German Supply Chain Act and proposed EU Corporate Sustainability Due Diligence Directive increase compliance complexity.",
                "source": "Supply Chain Analysis",
                "confidence": 0.4
            },
            "financial_regulation": {
                "cause": "Recent financial regulations include Basel III implementation, increased capital requirements, and enhanced stress testing mandates following economic volatility.",
                "source": "Financial Regulatory Updates",
                "confidence": 0.4
            }
        }
        
        if risk_category in fallback_causes:
            result = fallback_causes[risk_category].copy()
            result.update({
                "category": risk_category,
                "query": search_query,
                "url": ""
            })
            return result
        
        return None
    
    @property
    def name(self) -> str:
        return "risk_researcher"
    
    @property
    def description(self) -> str:
        return "Research underlying causes and specific regulations behind reported risks"

class AgenticRAG:
    """Main agentic RAG system with memory, tools, and self-healing"""
    
    def __init__(self, openai_api_key: str):
        self.client = OpenAI(api_key=openai_api_key)
        self.memory_manager = MemoryManager()
        self.tools = {}
        self.conversation_history: Dict[str, List[Dict]] = {}
        
        # Initialize tools
        self._initialize_tools()
    
    def _initialize_tools(self):
        """Initialize available tools"""
        self.tools = {
            "vector_search": VectorSearchTool(None),
            "web_search": WebSearchTool(),
            "database_query": DatabaseQueryTool(),
            "risk_researcher": RiskResearchTool()
        }
    
    async def process_query(self, query: str, conversation_id: str) -> Dict[str, Any]:
        """Process a query with agentic capabilities"""
        
        # Step 1: Analyze query intent and extract entities
        query_context = await self._analyze_query(query, conversation_id)
        
        # Step 2: Retrieve relevant memories
        relevant_memories = self.memory_manager.retrieve_relevant_memories(
            query, conversation_id
        )
        
        # Step 3: Select and execute appropriate tools
        tool_results = await self._execute_tools(query_context, relevant_memories)
        
        # Step 4: Self-healing - evaluate results quality
        quality_score = await self._evaluate_results_quality(query_context, tool_results)
        
        # Step 5: If quality is low, iterate with different tools/queries
        if quality_score < 0.6:
            tool_results = await self._self_heal(query_context, tool_results, relevant_memories)
        
        # Step 6: Generate final response
        response = await self._generate_response(query_context, tool_results, relevant_memories)
        
        # Step 7: Store interaction in memory
        await self._store_interaction(query_context, tool_results, response, conversation_id)
        
        return response
    
    async def _analyze_query(self, query: str, conversation_id: str) -> QueryContext:
        """Analyze query to understand intent and extract entities"""
        
        # Get conversation context
        conversation_context = ""
        if conversation_id in self.conversation_history:
            recent_turns = self.conversation_history[conversation_id][-3:]
            conversation_context = "\n".join([
                f"User: {turn['query']}\nAssistant: {turn['response'][:200]}..."
                for turn in recent_turns
            ])
        
        try:
            response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": """You are an AI assistant that analyzes user queries for intent and entities.
                        Respond with JSON containing:
                        - user_intent: brief description of what user wants
                        - entities: extracted entities (companies, dates, topics, etc.)
                        - confidence: 0-1 score of your understanding
                        
                        Context: This is for a financial risk analysis system."""
                    },
                    {
                        "role": "user",
                        "content": f"Query: {query}\n\nConversation context:\n{conversation_context}"
                    }
                ],
                max_tokens=200,
                temperature=0.1
            )
            
            analysis = json.loads(response.choices[0].message.content)
            
            return QueryContext(
                query=query,
                conversation_id=conversation_id,
                user_intent=analysis.get('user_intent', ''),
                extracted_entities=analysis.get('entities', {}),
                confidence=analysis.get('confidence', 0.5)
            )
            
        except Exception as e:
            logger.error(f"Query analysis failed: {e}")
            return QueryContext(
                query=query,
                conversation_id=conversation_id,
                user_intent="general_query",
                confidence=0.3
            )
    
    async def _execute_tools(self, query_context: QueryContext, 
                           memories: List[Memory]) -> List[ToolResult]:
        """Execute appropriate tools based on query context"""
        
        results = []
        
        # Always try vector search first
        vector_context = {
            'max_results': 10,
            'company_filter': query_context.extracted_entities.get('companies'),
            'date_filter': query_context.extracted_entities.get('dates'),
            'risk_topic_filter': query_context.extracted_entities.get('risk_topics')
        }
        
        vector_result = await self.tools["vector_search"].execute(
            query_context.query, vector_context
        )
        results.append(vector_result)
        
        # Add database query if specific data is needed
        if any(keyword in query_context.user_intent.lower() 
               for keyword in ['statistics', 'count', 'companies', 'stats']):
            db_context = {'query_type': 'stats'}
            if 'companies' in query_context.user_intent.lower():
                db_context['query_type'] = 'companies'
            
            db_result = await self.tools["database_query"].execute(
                query_context.query, db_context
            )
            results.append(db_result)
        
        # Add risk research if we have good vector results to analyze
        if vector_result.success and vector_result.data:
            # Extract companies and risk factors from vector results
            companies = []
            risk_factors = []
            
            for risk_factor in vector_result.data[:3]:  # Use top 3 results
                if hasattr(risk_factor, 'company_name'):
                    companies.append(risk_factor.company_name)
                if hasattr(risk_factor, 'chunk_text'):
                    risk_factors.append(risk_factor.chunk_text)
            
            # Remove duplicates and limit companies
            companies = list(set(companies))[:2]
            
            # Only run research if we have relevant risk indicators
            if any(keyword in query_context.query.lower() for keyword in 
                   ['why', 'cause', 'reason', 'regulation', 'law', 'policy', 'behind']):
                
                research_context = {
                    'companies': companies,
                    'risk_factors': risk_factors
                }
                
                research_result = await self.tools["risk_researcher"].execute(
                    query_context.query, research_context
                )
                results.append(research_result)
        
        # Add web search if vector search yields poor results
        if vector_result.confidence < 0.5:
            web_result = await self.tools["web_search"].execute(
                query_context.query, {}
            )
            results.append(web_result)
        
        return results
    
    async def _evaluate_results_quality(self, query_context: QueryContext, 
                                      tool_results: List[ToolResult]) -> float:
        """Evaluate the quality of tool results"""
        
        if not tool_results:
            return 0.0
        
        # Simple quality scoring based on:
        # 1. Number of successful tools
        # 2. Average confidence
        # 3. Data quality
        
        successful_tools = [r for r in tool_results if r.success]
        if not successful_tools:
            return 0.0
        
        avg_confidence = sum(r.confidence for r in successful_tools) / len(successful_tools)
        success_ratio = len(successful_tools) / len(tool_results)
        
        # Check if we have actual data
        has_data = any(r.data for r in successful_tools)
        data_quality = 0.8 if has_data else 0.2
        
        quality_score = (avg_confidence * 0.4 + success_ratio * 0.3 + data_quality * 0.3)
        
        return min(quality_score, 1.0)
    
    async def _self_heal(self, query_context: QueryContext, 
                        initial_results: List[ToolResult], 
                        memories: List[Memory]) -> List[ToolResult]:
        """Self-healing mechanism to improve results"""
        
        logger.info("Self-healing: Initial results quality was low, attempting to improve...")
        
        # Strategy 1: Reformulate query based on memory context
        memory_context = " ".join([m.content for m in memories[-3:]])
        
        try:
            response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": "Reformulate the user query to be more specific and likely to find relevant information."
                    },
                    {
                        "role": "user",
                        "content": f"Original query: {query_context.query}\nContext: {memory_context}\nReformulate for better results:"
                    }
                ],
                max_tokens=100,
                temperature=0.3
            )
            
            reformulated_query = response.choices[0].message.content.strip()
            
            # Re-execute vector search with reformulated query
            vector_result = await self.tools["vector_search"].execute(
                reformulated_query, {'max_results': 15}
            )
            
            # If still poor, try web search with original query
            if vector_result.confidence < 0.5:
                web_result = await self.tools["web_search"].execute(
                    query_context.query, {}
                )
                return initial_results + [vector_result, web_result]
            else:
                return initial_results + [vector_result]
                
        except Exception as e:
            logger.error(f"Self-healing failed: {e}")
            return initial_results
    
    async def _generate_response(self, query_context: QueryContext, 
                               tool_results: List[ToolResult], 
                               memories: List[Memory]) -> Dict[str, Any]:
        """Generate final response using all available information"""
        
        # Prepare context from tool results
        context_parts = []
        
        for result in tool_results:
            if result.success and result.data:
                if result.tool_name == "vector_search":
                    risk_factors = result.data[:3]  # Top 3 results
                    for rf in risk_factors:
                        context_parts.append(
                            f"Company: {rf.company_name} ({rf.company_ticker})\n"
                            f"Risk Factor: {rf.chunk_text[:300]}..."
                        )
                elif result.tool_name == "database_query":
                    context_parts.append(f"Database info: {result.data}")
                elif result.tool_name == "web_search":
                    for item in result.data[:2]:
                        context_parts.append(f"Web source: {item.get('snippet', '')}")
                elif result.tool_name == "risk_researcher":
                    # Include research findings about underlying causes
                    for research in result.data[:3]:  # Top 3 research findings
                        context_parts.append(
                            f"Research Finding ({research.get('category', 'Unknown')}):\n"
                            f"Underlying Cause: {research.get('cause', '')}\n"
                            f"Source: {research.get('source', '')}"
                        )
        
        # Add relevant memories
        memory_context = []
        for memory in memories[-3:]:
            memory_context.append(f"Previous context: {memory.content}")
        
        combined_context = "\n\n".join(context_parts + memory_context)
        
        try:
            response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": """You are an expert financial analyst with memory of previous conversations and access to real-time research.
                        Provide comprehensive, accurate answers about SEC 10-K risk factors and their underlying causes.
                        When research findings are available, explain the specific regulations, laws, or events behind the risks.
                        Use the provided context including risk factors from SEC filings and research findings about underlying causes.
                        Be specific and cite sources when possible. When citing research findings, mention the source and category."""
                    },
                    {
                        "role": "user",
                        "content": f"Question: {query_context.query}\n\nContext:\n{combined_context}"
                    }
                ],
                max_tokens=600,
                temperature=0.2
            )
            
            generated_answer = response.choices[0].message.content
            
            return {
                "query": query_context.query,
                "answer": generated_answer,
                "sources": [r for r in tool_results if r.success],
                "confidence": query_context.confidence,
                "memories_used": len(memories),
                "self_healed": len([r for r in tool_results if "reformulated" in str(r.data)]) > 0
            }
            
        except Exception as e:
            logger.error(f"Response generation failed: {e}")
            return {
                "query": query_context.query,
                "answer": "I apologize, but I encountered an error generating a response.",
                "sources": [],
                "confidence": 0.0,
                "error": str(e)
            }
    
    async def _store_interaction(self, query_context: QueryContext, 
                               tool_results: List[ToolResult], 
                               response: Dict[str, Any], 
                               conversation_id: str):
        """Store the interaction in memory"""
        
        # Store query context
        self.memory_manager.add_memory(
            content=f"User asked: {query_context.query}",
            context=f"Intent: {query_context.user_intent}",
            conversation_id=conversation_id,
            memory_type="short_term",
            tags=["user_query"]
        )
        
        # Store successful tool results
        for result in tool_results:
            if result.success:
                self.memory_manager.add_memory(
                    content=f"Tool {result.tool_name} found relevant information",
                    context=f"Confidence: {result.confidence}, Data: {str(result.data)[:200]}",
                    conversation_id=conversation_id,
                    memory_type="short_term",
                    tags=["tool_result", result.tool_name]
                )
        
        # Store response
        self.memory_manager.add_memory(
            content=f"Provided answer: {response['answer'][:200]}...",
            context=f"Query: {query_context.query}",
            conversation_id=conversation_id,
            memory_type="long_term" if response.get("confidence", 0) > 0.7 else "short_term",
            tags=["assistant_response"]
        )
        
        # Update conversation history
        if conversation_id not in self.conversation_history:
            self.conversation_history[conversation_id] = []
        
        self.conversation_history[conversation_id].append({
            "query": query_context.query,
            "response": response["answer"],
            "timestamp": datetime.now().isoformat(),
            "confidence": response.get("confidence", 0.0)
        })