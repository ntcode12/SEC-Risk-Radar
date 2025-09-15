import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, List, Any, Tuple
from dataclasses import dataclass
from openai import OpenAI
from .agents import ToolResult, QueryContext

logger = logging.getLogger(__name__)

@dataclass
class ReflectionResult:
    """Result of reflection analysis"""
    quality_score: float
    improvement_suggestions: List[str]
    reasoning: str
    should_retry: bool
    alternative_approaches: List[str]
    confidence: float

class ReflectionAgent:
    """
    Specialized agent for self-healing reasoning and quality assessment.
    This agent reflects on the quality of RAG responses and suggests improvements.
    """
    
    def __init__(self, openai_api_key: str):
        self.client = OpenAI(api_key=openai_api_key)
        self.reflection_history: List[Dict] = []
    
    async def reflect_on_response(self, 
                                query_context: QueryContext,
                                tool_results: List[ToolResult],
                                generated_response: str,
                                user_feedback: str = None) -> ReflectionResult:
        """
        Analyze the quality of a RAG response and suggest improvements
        """
        
        # Prepare context for reflection
        context = self._prepare_reflection_context(query_context, tool_results, generated_response)
        
        try:
            reflection_prompt = self._build_reflection_prompt(context, user_feedback)
            
            response = await self.client.chat.completions.create(
                model="gpt-4",  # Use GPT-4 for better reasoning
                messages=reflection_prompt,
                max_tokens=800,
                temperature=0.1
            )
            
            reflection_analysis = self._parse_reflection_response(response.choices[0].message.content)
            
            # Store reflection for learning
            self._store_reflection(query_context, tool_results, generated_response, reflection_analysis)
            
            return reflection_analysis
            
        except Exception as e:
            logger.error(f"Reflection failed: {e}")
            return ReflectionResult(
                quality_score=0.5,
                improvement_suggestions=["Reflection system encountered an error"],
                reasoning="Unable to perform reflection due to technical issues",
                should_retry=False,
                alternative_approaches=[],
                confidence=0.0
            )
    
    def _prepare_reflection_context(self, 
                                  query_context: QueryContext,
                                  tool_results: List[ToolResult],
                                  generated_response: str) -> Dict[str, Any]:
        """Prepare context for reflection analysis"""
        
        # Analyze tool results
        successful_tools = [r for r in tool_results if r.success]
        failed_tools = [r for r in tool_results if not r.success]
        
        # Calculate metrics
        avg_confidence = sum(r.confidence for r in successful_tools) / len(successful_tools) if successful_tools else 0
        total_execution_time = sum(r.execution_time for r in tool_results)
        
        # Extract data quality indicators
        data_coverage = self._assess_data_coverage(tool_results)
        source_diversity = len(set(r.tool_name for r in successful_tools))
        
        return {
            "original_query": query_context.query,
            "user_intent": query_context.user_intent,
            "extracted_entities": query_context.extracted_entities,
            "query_confidence": query_context.confidence,
            "successful_tools": len(successful_tools),
            "failed_tools": len(failed_tools),
            "avg_tool_confidence": avg_confidence,
            "total_execution_time": total_execution_time,
            "data_coverage": data_coverage,
            "source_diversity": source_diversity,
            "generated_response": generated_response,
            "response_length": len(generated_response),
            "tool_details": [
                {
                    "name": r.tool_name,
                    "success": r.success,
                    "confidence": r.confidence,
                    "data_available": bool(r.data),
                    "error": r.error_message
                }
                for r in tool_results
            ]
        }
    
    def _assess_data_coverage(self, tool_results: List[ToolResult]) -> float:
        """Assess how well the tools covered the information need"""
        
        coverage_score = 0.0
        
        for result in tool_results:
            if result.success and result.data:
                if result.tool_name == "vector_search":
                    # Check if we got relevant risk factors
                    if isinstance(result.data, list) and len(result.data) > 0:
                        coverage_score += 0.4
                elif result.tool_name == "database_query":
                    # Check if we got specific data
                    if result.data:
                        coverage_score += 0.3
                elif result.tool_name == "web_search":
                    # Check if we got additional context
                    if isinstance(result.data, list) and len(result.data) > 0:
                        coverage_score += 0.2
        
        return min(coverage_score, 1.0)
    
    def _build_reflection_prompt(self, context: Dict[str, Any], user_feedback: str = None) -> List[Dict]:
        """Build the reflection prompt for the LLM"""
        
        system_prompt = """You are a reflection agent that analyzes the quality of RAG (Retrieval-Augmented Generation) responses.
        
        Your job is to:
        1. Assess the quality of the response based on query fulfillment, accuracy, and completeness
        2. Identify potential improvements
        3. Suggest alternative approaches if needed
        4. Determine if a retry with different strategy would be beneficial
        
        Respond with JSON in this format:
        {
            "quality_score": 0.0-1.0,
            "improvement_suggestions": ["suggestion1", "suggestion2"],
            "reasoning": "detailed analysis of strengths and weaknesses",
            "should_retry": true/false,
            "alternative_approaches": ["approach1", "approach2"],
            "confidence": 0.0-1.0
        }
        
        Consider these factors:
        - Query-response alignment
        - Information completeness
        - Source quality and diversity
        - Response coherence and clarity
        - Tool execution success
        - Data coverage
        """
        
        user_content = f"""
        Please analyze this RAG interaction:
        
        QUERY ANALYSIS:
        - Original Query: {context['original_query']}
        - User Intent: {context['user_intent']}
        - Extracted Entities: {context['extracted_entities']}
        - Query Understanding Confidence: {context['query_confidence']}
        
        TOOL EXECUTION:
        - Successful Tools: {context['successful_tools']}
        - Failed Tools: {context['failed_tools']}
        - Average Tool Confidence: {context['avg_tool_confidence']:.2f}
        - Execution Time: {context['total_execution_time']:.2f}s
        - Data Coverage: {context['data_coverage']:.2f}
        - Source Diversity: {context['source_diversity']}
        
        TOOL DETAILS:
        {json.dumps(context['tool_details'], indent=2)}
        
        GENERATED RESPONSE:
        {context['generated_response']}
        
        RESPONSE METRICS:
        - Length: {context['response_length']} characters
        """
        
        if user_feedback:
            user_content += f"\n\nUSER FEEDBACK:\n{user_feedback}"
        
        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content}
        ]
    
    def _parse_reflection_response(self, response: str) -> ReflectionResult:
        """Parse the reflection response from the LLM"""
        
        try:
            analysis = json.loads(response)
            
            return ReflectionResult(
                quality_score=float(analysis.get('quality_score', 0.5)),
                improvement_suggestions=analysis.get('improvement_suggestions', []),
                reasoning=analysis.get('reasoning', 'No reasoning provided'),
                should_retry=bool(analysis.get('should_retry', False)),
                alternative_approaches=analysis.get('alternative_approaches', []),
                confidence=float(analysis.get('confidence', 0.5))
            )
            
        except (json.JSONDecodeError, KeyError, ValueError) as e:
            logger.error(f"Failed to parse reflection response: {e}")
            
            # Fallback: simple heuristic analysis
            return self._fallback_reflection_analysis(response)
    
    def _fallback_reflection_analysis(self, response: str) -> ReflectionResult:
        """Fallback reflection analysis when JSON parsing fails"""
        
        # Simple heuristic based on response content
        quality_indicators = ['accurate', 'comprehensive', 'relevant', 'detailed']
        improvement_indicators = ['incomplete', 'unclear', 'missing', 'error']
        
        quality_score = 0.5
        for indicator in quality_indicators:
            if indicator.lower() in response.lower():
                quality_score += 0.1
        
        for indicator in improvement_indicators:
            if indicator.lower() in response.lower():
                quality_score -= 0.1
        
        quality_score = max(0.0, min(1.0, quality_score))
        
        return ReflectionResult(
            quality_score=quality_score,
            improvement_suggestions=["Consider alternative search strategies"],
            reasoning=response[:200] + "..." if len(response) > 200 else response,
            should_retry=quality_score < 0.6,
            alternative_approaches=["Try different keywords", "Use additional tools"],
            confidence=0.3
        )
    
    def _store_reflection(self, 
                         query_context: QueryContext,
                         tool_results: List[ToolResult],
                         generated_response: str,
                         reflection: ReflectionResult):
        """Store reflection results for learning and improvement"""
        
        reflection_entry = {
            "timestamp": datetime.now().isoformat(),
            "query": query_context.query,
            "user_intent": query_context.user_intent,
            "tool_success_rate": len([r for r in tool_results if r.success]) / len(tool_results),
            "response_length": len(generated_response),
            "quality_score": reflection.quality_score,
            "should_retry": reflection.should_retry,
            "confidence": reflection.confidence,
            "improvement_suggestions": reflection.improvement_suggestions
        }
        
        self.reflection_history.append(reflection_entry)
        
        # Keep only recent reflections (last 100)
        if len(self.reflection_history) > 100:
            self.reflection_history = self.reflection_history[-100:]
    
    async def suggest_improvements(self, 
                                 query_context: QueryContext,
                                 reflection: ReflectionResult) -> Dict[str, Any]:
        """Generate specific improvement suggestions based on reflection"""
        
        improvements = {
            "query_reformulation": None,
            "tool_adjustments": [],
            "search_refinements": [],
            "alternative_strategy": None
        }
        
        try:
            # Generate query reformulation if needed
            if reflection.quality_score < 0.7:
                improvements["query_reformulation"] = await self._generate_query_reformulation(
                    query_context, reflection
                )
            
            # Suggest tool adjustments
            improvements["tool_adjustments"] = self._suggest_tool_adjustments(reflection)
            
            # Suggest search refinements
            improvements["search_refinements"] = self._suggest_search_refinements(
                query_context, reflection
            )
            
            # Suggest alternative strategy if major issues
            if reflection.quality_score < 0.5:
                improvements["alternative_strategy"] = await self._suggest_alternative_strategy(
                    query_context, reflection
                )
            
        except Exception as e:
            logger.error(f"Failed to generate improvements: {e}")
        
        return improvements
    
    async def _generate_query_reformulation(self, 
                                          query_context: QueryContext,
                                          reflection: ReflectionResult) -> str:
        """Generate a reformulated query to improve results"""
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert at reformulating queries to improve search results. Given a query and feedback about poor results, suggest a better version."
                    },
                    {
                        "role": "user",
                        "content": f"""
                        Original query: {query_context.query}
                        User intent: {query_context.user_intent}
                        Quality issues: {reflection.reasoning}
                        
                        Suggest a reformulated query that would likely find better information:
                        """
                    }
                ],
                max_tokens=100,
                temperature=0.3
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Query reformulation failed: {e}")
            return query_context.query
    
    def _suggest_tool_adjustments(self, reflection: ReflectionResult) -> List[str]:
        """Suggest adjustments to tool usage"""
        
        adjustments = []
        
        if "vector_search" in reflection.reasoning.lower():
            if "no results" in reflection.reasoning.lower():
                adjustments.append("Increase vector search result limit")
                adjustments.append("Try broader search terms")
            elif "poor quality" in reflection.reasoning.lower():
                adjustments.append("Adjust vector search similarity threshold")
        
        if "database" in reflection.reasoning.lower():
            adjustments.append("Try different database query approach")
            adjustments.append("Include more specific filters")
        
        if "web search" in reflection.reasoning.lower():
            adjustments.append("Use more specific web search queries")
            adjustments.append("Try different search engines or sources")
        
        # Default suggestions
        if not adjustments:
            adjustments.extend([
                "Try additional tool combinations",
                "Adjust search parameters",
                "Use parallel tool execution"
            ])
        
        return adjustments
    
    def _suggest_search_refinements(self, 
                                  query_context: QueryContext,
                                  reflection: ReflectionResult) -> List[str]:
        """Suggest search refinements based on context"""
        
        refinements = []
        
        # Based on extracted entities
        entities = query_context.extracted_entities
        
        if entities.get('companies'):
            refinements.append(f"Focus search on companies: {', '.join(entities['companies'])}")
        
        if entities.get('risk_topics'):
            refinements.append(f"Filter by risk topics: {', '.join(entities['risk_topics'])}")
        
        if entities.get('dates'):
            refinements.append(f"Apply date filters: {entities['dates']}")
        
        # Based on reflection feedback
        if "too broad" in reflection.reasoning.lower():
            refinements.append("Add more specific keywords")
            refinements.append("Include industry-specific terms")
        
        if "too narrow" in reflection.reasoning.lower():
            refinements.append("Use broader search terms")
            refinements.append("Remove restrictive filters")
        
        return refinements
    
    async def _suggest_alternative_strategy(self, 
                                          query_context: QueryContext,
                                          reflection: ReflectionResult) -> str:
        """Suggest alternative approach for major quality issues"""
        
        try:
            response = await self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {
                        "role": "system",
                        "content": "You are a strategic advisor for information retrieval systems. Suggest alternative approaches when standard methods fail."
                    },
                    {
                        "role": "user",
                        "content": f"""
                        Query: {query_context.query}
                        Current approach failed because: {reflection.reasoning}
                        Quality score: {reflection.quality_score}
                        
                        Suggest a completely different strategy to find this information:
                        """
                    }
                ],
                max_tokens=200,
                temperature=0.4
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            logger.error(f"Alternative strategy suggestion failed: {e}")
            return "Try breaking down the query into smaller, more specific questions"
    
    def get_reflection_insights(self) -> Dict[str, Any]:
        """Get insights from reflection history for system improvement"""
        
        if not self.reflection_history:
            return {"message": "No reflection history available"}
        
        recent_reflections = self.reflection_history[-20:]  # Last 20 reflections
        
        avg_quality = sum(r['quality_score'] for r in recent_reflections) / len(recent_reflections)
        retry_rate = sum(1 for r in recent_reflections if r['should_retry']) / len(recent_reflections)
        avg_confidence = sum(r['confidence'] for r in recent_reflections) / len(recent_reflections)
        
        # Most common improvement suggestions
        all_suggestions = []
        for r in recent_reflections:
            all_suggestions.extend(r['improvement_suggestions'])
        
        suggestion_counts = {}
        for suggestion in all_suggestions:
            suggestion_counts[suggestion] = suggestion_counts.get(suggestion, 0) + 1
        
        top_suggestions = sorted(suggestion_counts.items(), key=lambda x: x[1], reverse=True)[:5]
        
        return {
            "total_reflections": len(self.reflection_history),
            "recent_avg_quality": avg_quality,
            "retry_rate": retry_rate,
            "avg_confidence": avg_confidence,
            "top_improvement_suggestions": top_suggestions,
            "quality_trend": [r['quality_score'] for r in recent_reflections[-10:]],
            "success_indicators": {
                "high_quality_responses": sum(1 for r in recent_reflections if r['quality_score'] > 0.8),
                "low_retry_rate": retry_rate < 0.3,
                "improving_confidence": avg_confidence > 0.6
            }
        }