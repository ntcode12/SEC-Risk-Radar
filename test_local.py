#!/usr/bin/env python3
"""
Test script for local 10-K Risk Radar API
"""

import requests
import json
import time

API_BASE = "http://localhost:8000"

def test_endpoints():
    """Test all API endpoints"""
    print("🧪 Testing 10-K Risk Radar Local API")
    print("=" * 50)
    
    # Test 1: Root endpoint
    print("\n1. Testing Root Endpoint:")
    try:
        response = requests.get(f"{API_BASE}/")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Status: {data.get('status', 'unknown')}")
            print(f"✅ Version: {data.get('version', 'unknown')}")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 2: Health check
    print("\n2. Testing Health Check:")
    try:
        response = requests.get(f"{API_BASE}/health")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Status: {data.get('status', 'unknown')}")
            print(f"✅ Data Sources: {data.get('data_sources', 'unknown')}")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 3: Companies
    print("\n3. Testing Companies:")
    try:
        response = requests.get(f"{API_BASE}/companies")
        if response.status_code == 200:
            data = response.json()
            companies = data.get('companies', [])
            print(f"✅ Companies available: {len(companies)}")
            for company in companies[:3]:
                print(f"   • {company['name']} ({company['ticker']})")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 4: Risk Topics
    print("\n4. Testing Risk Topics:")
    try:
        response = requests.get(f"{API_BASE}/risk-topics")
        if response.status_code == 200:
            data = response.json()
            topics = data.get('risk_topics', [])
            print(f"✅ Risk topics: {len(topics)}")
            print(f"   Topics: {', '.join(topics[:5])}...")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 5: Query endpoint
    print("\n5. Testing Query Endpoint:")
    test_queries = [
        "cybersecurity risks",
        "supply chain disruption", 
        "regulatory compliance",
        "environmental risks"
    ]
    
    for query in test_queries:
        print(f"\n   Testing query: '{query}'")
        try:
            response = requests.post(f"{API_BASE}/query", json={
                "query": query,
                "max_results": 3
            })
            
            if response.status_code == 200:
                data = response.json()
                print(f"   ✅ Results: {data.get('total_results', 0)}")
                print(f"   ✅ Answer: {data.get('generated_answer', '')[:100]}...")
                
                # Show first result
                results = data.get('results', [])
                if results:
                    first = results[0]
                    print(f"   📊 Top Result: {first.get('company_name', 'Unknown')} - {first.get('similarity_score', 0):.2f}")
            else:
                print(f"   ❌ Failed: {response.status_code}")
        except Exception as e:
            print(f"   ❌ Error: {e}")
    
    print("\n" + "=" * 50)
    print("🎉 Local API testing completed!")

def test_web_interface():
    """Test if web interface can connect"""
    print("\n🌐 Testing Web Interface Integration:")
    
    # Check if web interface files exist
    import os
    web_file = "/Users/nichollastidow/Documents/Coding/integration_project/web/index.html"
    
    if os.path.exists(web_file):
        print("✅ Web interface file found")
        print("📝 To test web interface:")
        print("   1. Start the API: python local_test_app.py")
        print("   2. Open web/index.html in browser") 
        print("   3. Update API URL in index.html to: http://localhost:8000")
    else:
        print("❌ Web interface file not found")

if __name__ == "__main__":
    print("🚀 10-K Risk Radar Local Testing")
    print("Make sure the API is running: python local_test_app.py")
    print("Press Enter to start testing...")
    input()
    
    test_endpoints()
    test_web_interface()
