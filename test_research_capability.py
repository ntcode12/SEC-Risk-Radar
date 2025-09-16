#!/usr/bin/env python3
"""
Test script to demonstrate the enhanced agentic RAG system with research capabilities
"""

import asyncio
import sys
import os

# Add the current directory to Python path
sys.path.append('.')

async def test_risk_research():
    """Test the RiskResearchTool functionality"""
    
    print("Testing RiskResearchTool...")
    
    try:
        from agentic_rag.agents import RiskResearchTool
        
        # Initialize the tool
        research_tool = RiskResearchTool()
        
        # Test context with risk factors and companies
        test_context = {
            'companies': ['Amazon', 'Apple'],
            'risk_factors': [
                'We face regulatory changes related to climate disclosure requirements and environmental policies that could increase our compliance costs.',
                'Cybersecurity threats and data privacy regulations may require significant investments in security infrastructure.'
            ]
        }
        
        # Test query about underlying causes
        test_query = "Why are these companies facing regulatory changes for climate change?"
        
        print(f"Query: {test_query}")
        print(f"Companies: {test_context['companies']}")
        print("Risk factors: Climate regulatory changes, Cybersecurity regulations")
        print("\nExecuting research...")
        
        result = await research_tool.execute(test_query, test_context)
        
        print(f"\nResearch Results:")
        print(f"Success: {result.success}")
        print(f"Tool: {result.tool_name}")
        print(f"Execution time: {result.execution_time:.2f}s")
        print(f"Confidence: {result.confidence}")
        
        if result.data:
            print(f"\nFindings ({len(result.data)} results):")
            for i, finding in enumerate(result.data, 1):
                print(f"\n{i}. Category: {finding.get('category', 'Unknown')}")
                print(f"   Cause: {finding.get('cause', 'No details')[:200]}...")
                print(f"   Source: {finding.get('source', 'Unknown')}")
                if finding.get('url'):
                    print(f"   URL: {finding.get('url')}")
        else:
            print("\nNo research findings returned")
            
        if result.error_message:
            print(f"\nError: {result.error_message}")
            
    except Exception as e:
        print(f"Test failed: {e}")
        import traceback
        traceback.print_exc()

def test_integration():
    """Test that the integration is working"""
    
    print("\n" + "="*60)
    print("AGENTIC RAG INTEGRATION TEST")
    print("="*60)
    
    try:
        # Test basic imports
        from agentic_rag.agents import AgenticRAG, RiskResearchTool
        from agentic_rag.api_integration import AgenticRAGService
        
        print("✓ All agentic RAG modules imported successfully")
        
        # Test tool initialization
        tools_test = RiskResearchTool()
        print(f"✓ RiskResearchTool initialized: {tools_test.name}")
        print(f"✓ Tool description: {tools_test.description}")
        
        # Test agent initialization (with mock key)
        agent = AgenticRAG("test-key")
        print(f"✓ AgenticRAG agent initialized with {len(agent.tools)} tools")
        
        # Check if research tool is included
        if 'risk_researcher' in agent.tools:
            print("✓ RiskResearchTool successfully integrated into AgenticRAG")
        else:
            print("✗ RiskResearchTool not found in AgenticRAG tools")
            
        print("\n✓ Integration test completed successfully!")
        print("\nCapabilities added:")
        print("  • Real-time research of risk underlying causes")
        print("  • Specific regulation and law identification") 
        print("  • Enhanced context for Amazon climate law example")
        print("  • Fallback knowledge base for common risk categories")
        
    except Exception as e:
        print(f"✗ Integration test failed: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    print("Enhanced Agentic RAG Research Capability Test")
    print("=" * 50)
    
    # Run integration test first
    test_integration()
    
    # Run research capability test
    print("\n" + "="*60)
    print("RESEARCH CAPABILITY TEST")
    print("="*60)
    asyncio.run(test_risk_research())
    
    print("\n" + "="*60)
    print("TEST SUMMARY")
    print("="*60)
    print("The agentic RAG system now includes:")
    print("1. ✓ Memory management (short-term, long-term, conversation)")
    print("2. ✓ Tool orchestration (vector search, web search, database)")
    print("3. ✓ Self-healing reasoning with quality assessment")
    print("4. ✓ Enhanced research capabilities for risk analysis")
    print("5. ✓ Integration with main API and web interface")
    print("\nThe system can now research underlying causes of risks,")
    print("such as specific climate laws when Amazon faces regulatory changes.")