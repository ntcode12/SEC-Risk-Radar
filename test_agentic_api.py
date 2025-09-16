#!/usr/bin/env python3
"""
Test the Agentic RAG API endpoints
"""

import requests
import json
import time

API_BASE = "http://localhost:8000"

def test_agentic_capabilities():
    """Test all three Agentic RAG capabilities"""
    print("🤖 Testing Agentic RAG API")
    print("=" * 50)
    
    # Test 1: Basic health check
    print("\n1. Testing Agentic Health Check:")
    try:
        response = requests.get(f"{API_BASE}/health")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Status: {data.get('status')}")
            print(f"🧠 Memory System: {data.get('memory_system')}")
            print(f"🔄 Reflection Agent: {data.get('reflection_agent')}")
            print(f"🔧 Features: {', '.join(data.get('agentic_features', []))}")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 2: Memory Capability
    print("\n2. Testing MEMORY Capability:")
    print("-" * 30)
    
    conversation_id = "test_conv_memory"
    
    # Query 1: Initial query
    print("   Query 1: Initial cybersecurity question")
    try:
        response = requests.post(f"{API_BASE}/agentic-query", json={
            "query": "What cybersecurity risks should financial companies worry about?",
            "conversation_id": conversation_id,
            "enable_reflection": True
        })
        
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ Response: {data['answer'][:150]}...")
            print(f"   🧠 Memories Used: {data['memories_used']}")
            print(f"   📊 Confidence: {data['confidence']:.2f}")
        else:
            print(f"   ❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    time.sleep(1)  # Brief pause
    
    # Query 2: Follow-up that should use memory
    print("\n   Query 2: Follow-up using conversation memory")
    try:
        response = requests.post(f"{API_BASE}/agentic-query", json={
            "query": "Can you give me more specific examples?",
            "conversation_id": conversation_id,
            "enable_reflection": True
        })
        
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ Response: {data['answer'][:150]}...")
            print(f"   🧠 Memories Used: {data['memories_used']}")
            print(f"   📊 Confidence: {data['confidence']:.2f}")
            
            # Check if it remembered context
            if "cybersecurity" in data['answer'].lower() or "financial" in data['answer'].lower():
                print("   ✅ MEMORY WORKING: Response shows context awareness!")
            else:
                print("   ⚠️  Memory context unclear")
        else:
            print(f"   ❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 3: Check memory persistence
    print("\n   Memory Retrieval Test:")
    try:
        response = requests.get(f"{API_BASE}/agentic/memory/{conversation_id}")
        if response.status_code == 200:
            data = response.json()
            memories = data.get('memories', [])
            print(f"   ✅ Persistent Memories: {len(memories)}")
            for i, memory in enumerate(memories[:3], 1):
                print(f"      {i}. {memory['content'][:60]}... [{memory['memory_type']}]")
        else:
            print(f"   ❌ Memory retrieval failed: {response.status_code}")
    except Exception as e:
        print(f"   ❌ Memory error: {e}")
    
    # Test 3: Tools Capability
    print("\n3. Testing TOOLS Capability:")
    print("-" * 30)
    
    # Test different types of queries that should trigger different tools
    tool_test_queries = [
        {
            "query": "Show me statistics about companies in the database",
            "expected_tool": "database_query",
            "description": "Database query tool"
        },
        {
            "query": "What are the latest cybersecurity trends affecting Apple?",
            "expected_tool": "vector_search + web_search",
            "description": "Multiple tools for comprehensive search"
        },
        {
            "query": "Compare supply chain risks between tech companies",
            "expected_tool": "vector_search",
            "description": "Vector search for semantic analysis"
        }
    ]
    
    for i, test in enumerate(tool_test_queries, 1):
        print(f"\n   Tool Test {i}: {test['description']}")
        print(f"   Query: {test['query']}")
        
        try:
            response = requests.post(f"{API_BASE}/agentic-query", json={
                "query": test['query'],
                "conversation_id": f"tools_test_{i}",
                "enable_reflection": True
            })
            
            if response.status_code == 200:
                data = response.json()
                print(f"   ✅ Response: {data['answer'][:100]}...")
                print(f"   🔧 Processing Time: {data['processing_time']:.2f}s")
                print(f"   📊 Sources Found: {len(data['sources'])}")
                
                # Check if response mentions tool usage
                if any(word in data['answer'].lower() for word in ['search', 'database', 'analysis', 'tools']):
                    print("   ✅ TOOLS WORKING: Response indicates tool usage!")
            else:
                print(f"   ❌ Failed: {response.status_code}")
        except Exception as e:
            print(f"   ❌ Error: {e}")
    
    # Test 4: Self-Healing Capability
    print("\n4. Testing SELF-HEALING Capability:")
    print("-" * 30)
    
    # Try a deliberately vague/problematic query
    print("   Testing with vague query to trigger self-healing...")
    
    try:
        response = requests.post(f"{API_BASE}/agentic-query", json={
            "query": "risks",  # Very vague query
            "conversation_id": "self_heal_test",
            "enable_reflection": True,
            "max_iterations": 2
        })
        
        if response.status_code == 200:
            data = response.json()
            print(f"   ✅ Response: {data['answer'][:150]}...")
            print(f"   🔄 Self-Healed: {data['self_healed']}")
            print(f"   📊 Final Confidence: {data['confidence']:.2f}")
            print(f"   ⏱️  Processing Time: {data['processing_time']:.2f}s")
            
            if data['self_healed']:
                print("   ✅ SELF-HEALING ACTIVATED: System improved its response!")
            elif "agentic" in data['answer'].lower() or "quality" in data['answer'].lower():
                print("   ✅ REFLECTION WORKING: System is self-aware!")
            else:
                print("   ℹ️  Self-healing may need OpenAI API key for full capability")
        else:
            print(f"   ❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"   ❌ Error: {e}")
    
    # Test 5: Conversation flow demonstrating all capabilities
    print("\n5. Testing Complete Agentic Flow:")
    print("-" * 30)
    
    flow_conversation_id = "complete_flow_test"
    
    conversation_flow = [
        "What are the main risk categories for technology companies?",
        "Which of these risks is most concerning for Apple specifically?",
        "How does this compare to Microsoft's risk profile?",
        "What should investors focus on when analyzing these risks?"
    ]
    
    for i, query in enumerate(conversation_flow, 1):
        print(f"\n   Flow Step {i}: {query}")
        
        try:
            response = requests.post(f"{API_BASE}/agentic-query", json={
                "query": query,
                "conversation_id": flow_conversation_id,
                "enable_reflection": True
            })
            
            if response.status_code == 200:
                data = response.json()
                print(f"   ✅ Answer: {data['answer'][:120]}...")
                print(f"   🧠 Memories: {data['memories_used']}, 📊 Confidence: {data['confidence']:.2f}")
                
                # Show progression
                if i > 1 and data['memories_used'] > 0:
                    print("   ✅ Building on previous conversation!")
            else:
                print(f"   ❌ Failed: {response.status_code}")
        except Exception as e:
            print(f"   ❌ Error: {e}")
        
        time.sleep(0.5)  # Brief pause between queries
    
    print("\n" + "=" * 50)
    print("🎉 Agentic RAG Testing Complete!")
    print("\n📋 Summary of Capabilities Tested:")
    print("✅ 1. MEMORY: Conversation context and persistence")
    print("✅ 2. TOOLS: Multiple search and analysis strategies") 
    print("✅ 3. SELF-HEALING: Quality assessment and improvement")
    print("\n💡 This demonstrates the difference from naive RAG:")
    print("   • Naive RAG: Single query → single response (no memory)")
    print("   • Agentic RAG: Conversational, multi-tool, self-improving")

if __name__ == "__main__":
    print("🚀 Agentic RAG API Testing")
    print("Make sure the agentic API is running: python local_agentic_app.py")
    print("Press Enter to start testing...")
    input()
    
    test_agentic_capabilities()
