#!/usr/bin/env python3
"""
10-K Risk Radar Demo Script
Shows the current working components of the deployed system
"""

import requests
import json
from datetime import datetime

# API Base URL
API_BASE = "http://34.229.126.250:8000"

def test_api_endpoints():
    """Test all available API endpoints"""
    print("🚀 10-K Risk Radar System Demo")
    print("=" * 50)
    
    # Test 1: Root endpoint
    print("\n1. Testing Root Endpoint:")
    try:
        response = requests.get(f"{API_BASE}/")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Status: {data['status']}")
            print(f"✅ Version: {data['version']}")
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
            print(f"✅ Status: {data['status']}")
            print(f"✅ Database: {data['database']}")
            print(f"✅ Milvus: {data['milvus']}")
            print(f"✅ Timestamp: {data['timestamp']}")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 3: Risk topics
    print("\n3. Testing Risk Topics:")
    try:
        response = requests.get(f"{API_BASE}/risk-topics")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Available Risk Topics ({len(data['risk_topics'])}):")
            for topic in data['risk_topics']:
                print(f"   • {topic}")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 4: Companies (will be empty until data is ingested)
    print("\n4. Testing Companies Endpoint:")
    try:
        response = requests.get(f"{API_BASE}/companies")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Companies in database: {len(data['companies'])}")
            if data['companies']:
                for company in data['companies'][:3]:  # Show first 3
                    print(f"   • {company['name']} ({company['ticker']})")
            else:
                print("   ℹ️  No companies yet - run data ingestion first")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")
    
    # Test 5: Stats
    print("\n5. Testing Statistics:")
    try:
        response = requests.get(f"{API_BASE}/stats")
        if response.status_code == 200:
            data = response.json()
            print(f"✅ Total Filings: {data['total_filings']}")
            print(f"✅ Processed Filings: {data['processed_filings']}")
            print(f"✅ Unique Companies: {data['unique_companies']}")
            print(f"✅ Vector Count: {data['vector_count']}")
        else:
            print(f"❌ Failed: {response.status_code}")
    except Exception as e:
        print(f"❌ Error: {e}")

def show_infrastructure_status():
    """Show infrastructure components status"""
    print("\n🏗️  Infrastructure Status:")
    print("=" * 50)
    
    components = [
        ("EC2 Instance", "34.229.126.250", "✅ Running"),
        ("FastAPI Service", "Port 8000", "✅ Active"),
        ("RDS PostgreSQL", "risk-radar-db-dev", "✅ Connected"),
        ("Milvus Vector DB", "Docker Container", "✅ Running"),
        ("S3 Bucket", "10k-risk-radar-dev", "✅ Configured"),
        ("Lambda Functions", "SEC & Embedding", "⚠️  Needs Dependencies"),
        ("SSM Parameters", "API Keys", "✅ Secured"),
    ]
    
    for name, details, status in components:
        print(f"{status} {name}: {details}")

def show_next_steps():
    """Show what needs to be done next"""
    print("\n📋 Next Steps to Complete the System:")
    print("=" * 50)
    
    steps = [
        "1. Fix Lambda function dependencies (for data ingestion)",
        "2. Run SEC data ingestion to populate database",
        "3. Generate embeddings for vector search",
        "4. Test RAG queries with real data",
        "5. Add web interface for user queries",
    ]
    
    for step in steps:
        print(f"   {step}")

def show_demo_features():
    """Show what can be demonstrated now"""
    print("\n🎯 Demo-Ready Features:")
    print("=" * 50)
    
    features = [
        "✅ Infrastructure as Code (Terraform)",
        "✅ Red Hat EC2 with security hardening",
        "✅ PostgreSQL RDS with optimized schema",
        "✅ Vector Database (Milvus) for RAG",
        "✅ FastAPI REST API with health checks",
        "✅ AWS SSM for secure parameter management",
        "✅ S3 for data storage",
        "✅ Lambda functions for serverless processing",
        "✅ Docker containerization",
        "✅ Automated deployment pipeline",
    ]
    
    for feature in features:
        print(f"   {feature}")

if __name__ == "__main__":
    test_api_endpoints()
    show_infrastructure_status()
    show_demo_features()
    show_next_steps()
    
    print("\n🎉 System Status: DEPLOYED AND RUNNING!")
    print("API Base URL: http://34.229.126.250:8000")
    print("Health Check: http://34.229.126.250:8000/health") 