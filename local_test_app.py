#!/usr/bin/env python3
"""
Simple local test version of the 10-K Risk Radar API
Works without external dependencies for quick testing
"""

import json
import os
from datetime import datetime
from typing import List, Optional, Dict, Any

# Simple FastAPI replacement for testing
try:
    from fastapi import FastAPI, HTTPException
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    FASTAPI_AVAILABLE = True
except ImportError:
    print("FastAPI not available. Using simple HTTP server for testing.")
    FASTAPI_AVAILABLE = False

# Mock data for testing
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
    },
    {
        "company_name": "Amazon.com Inc.",
        "company_ticker": "AMZN", 
        "filing_date": "2024-02-01",
        "chunk_text": "Regulatory changes in key markets could significantly impact our business model and compliance costs. New data privacy regulations and antitrust scrutiny may require substantial operational changes.",
        "similarity_score": 0.85,
        "risk_topics": ["regulatory", "compliance"],
        "filing_url": "https://www.sec.gov/Archives/edgar/data/0001018724/sample-filing-1.htm"
    },
    {
        "company_name": "Tesla Inc.",
        "company_ticker": "TSLA",
        "filing_date": "2024-01-24",
        "chunk_text": "Climate change and environmental regulations may require significant capital expenditures for compliance and sustainability initiatives.",
        "similarity_score": 0.82,
        "risk_topics": ["environmental", "regulatory"],
        "filing_url": "https://www.sec.gov/Archives/edgar/data/0001318605/sample-filing-1.htm"
    }
]

RISK_TOPICS = ["cybersecurity", "supply_chain", "regulatory", "financial", "operational", "market", "technology", "environmental", "geopolitical", "talent"]

def search_mock_data(query: str, max_results: int = 10) -> List[Dict]:
    """Simple text search in mock data"""
    query_lower = query.lower()
    results = []
    
    for risk in MOCK_RISK_FACTORS:
        # Simple text matching
        if (query_lower in risk["chunk_text"].lower() or 
            any(topic in query_lower for topic in risk["risk_topics"]) or
            risk["company_name"].lower() in query_lower):
            results.append(risk)
    
    return results[:max_results]

def generate_mock_answer(query: str, results: List[Dict]) -> str:
    """Generate a mock AI response"""
    if not results:
        return "No relevant risk factors found for your query."
    
    companies = [r["company_name"] for r in results[:3]]
    risk_themes = set()
    for r in results:
        risk_themes.update(r["risk_topics"])
    
    return f"""Based on the analysis of SEC 10-K filings, here are the key insights for your query "{query}":

**Companies Analyzed:** {', '.join(companies)}

**Key Risk Themes:** {', '.join(list(risk_themes)[:5])}

**Summary:** The analysis reveals that {len(results)} relevant risk factors were identified across the queried companies. The most prominent risks include {', '.join(list(risk_themes)[:3])}.

**Key Finding:** {results[0]['chunk_text'][:200]}...

This analysis is based on {len(results)} risk factor excerpts from recent SEC filings."""

if FASTAPI_AVAILABLE:
    # FastAPI version
    
    class QueryRequest(BaseModel):
        query: str
        company_filter: Optional[List[str]] = None
        date_filter: Optional[str] = None
        risk_topic_filter: Optional[List[str]] = None
        max_results: Optional[int] = 10

    class RiskFactor(BaseModel):
        company_name: str
        company_ticker: str
        filing_date: str
        chunk_text: str
        similarity_score: float
        risk_topics: List[str]
        filing_url: str

    class QueryResponse(BaseModel):
        query: str
        results: List[RiskFactor]
        total_results: int
        processing_time: float
        generated_answer: str

    app = FastAPI(
        title="10-K Risk Radar - Local Test API",
        description="Local testing version with mock data",
        version="1.0.0-local"
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/")
    async def root():
        return {
            "message": "10-K Risk Radar - Local Test API",
            "version": "1.0.0-local",
            "status": "healthy",
            "note": "Using mock data for local testing"
        }

    @app.get("/health")
    async def health_check():
        return {
            "status": "healthy",
            "database": "mock_data",
            "milvus": "mock_vector_search",
            "timestamp": datetime.now().isoformat(),
            "data_sources": len(MOCK_RISK_FACTORS)
        }

    @app.get("/companies")
    async def get_companies():
        return {"companies": MOCK_COMPANIES}

    @app.get("/risk-topics")
    async def get_risk_topics():
        return {"risk_topics": RISK_TOPICS}

    @app.get("/stats")
    async def get_stats():
        return {
            "total_filings": len(MOCK_RISK_FACTORS),
            "processed_filings": len(MOCK_RISK_FACTORS),
            "unique_companies": len(MOCK_COMPANIES),
            "vector_count": len(MOCK_RISK_FACTORS),
            "date_range": {
                "earliest": "2024-01-24",
                "latest": "2024-10-31"
            }
        }

    @app.post("/query", response_model=QueryResponse)
    async def query_risk_factors(request: QueryRequest):
        start_time = datetime.now()
        
        # Simple mock search
        results = search_mock_data(request.query, request.max_results or 10)
        
        # Filter by company if specified
        if request.company_filter:
            results = [r for r in results if r["company_name"] in request.company_filter]
        
        # Filter by risk topics if specified  
        if request.risk_topic_filter:
            results = [r for r in results if any(topic in r["risk_topics"] for topic in request.risk_topic_filter)]
        
        # Generate mock answer
        generated_answer = generate_mock_answer(request.query, results)
        
        processing_time = (datetime.now() - start_time).total_seconds()
        
        return QueryResponse(
            query=request.query,
            results=[RiskFactor(**r) for r in results],
            total_results=len(results),
            processing_time=processing_time,
            generated_answer=generated_answer
        )

    if __name__ == "__main__":
        import uvicorn
        print("🚀 Starting 10-K Risk Radar Local Test API...")
        print("📊 Using mock data for testing")
        print("🔗 API will be available at: http://localhost:8000")
        print("📖 Interactive docs: http://localhost:8000/docs")
        uvicorn.run(app, host="0.0.0.0", port=8000)

else:
    # Simple HTTP server version
    from http.server import HTTPServer, BaseHTTPRequestHandler
    import urllib.parse
    
    class RequestHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self.send_json_response({
                    "message": "10-K Risk Radar - Local Test API",
                    "version": "1.0.0-local",
                    "status": "healthy"
                })
            elif self.path == "/health":
                self.send_json_response({
                    "status": "healthy",
                    "timestamp": datetime.now().isoformat()
                })
            elif self.path == "/companies":
                self.send_json_response({"companies": MOCK_COMPANIES})
            elif self.path == "/risk-topics":
                self.send_json_response({"risk_topics": RISK_TOPICS})
            else:
                self.send_json_response({"error": "Not found"}, 404)
        
        def do_POST(self):
            if self.path == "/query":
                content_length = int(self.headers['Content-Length'])
                post_data = self.rfile.read(content_length)
                try:
                    data = json.loads(post_data.decode('utf-8'))
                    query = data.get('query', '')
                    max_results = data.get('max_results', 10)
                    
                    results = search_mock_data(query, max_results)
                    response = {
                        "query": query,
                        "results": results,
                        "total_results": len(results),
                        "generated_answer": generate_mock_answer(query, results)
                    }
                    self.send_json_response(response)
                except Exception as e:
                    self.send_json_response({"error": str(e)}, 500)
            else:
                self.send_json_response({"error": "Not found"}, 404)
        
        def send_json_response(self, data, status_code=200):
            self.send_response(status_code)
            self.send_header('Content-type', 'application/json')
            self.send_header('Access-Control-Allow-Origin', '*')
            self.end_headers()
            self.wfile.write(json.dumps(data, indent=2).encode())
    
    def run_simple_server():
        server_address = ('', 8000)
        httpd = HTTPServer(server_address, RequestHandler)
        print("🚀 Starting 10-K Risk Radar Local Test API...")
        print("📊 Using mock data for testing")
        print("🔗 API available at: http://localhost:8000")
        print("❗ Note: FastAPI not available, using simple HTTP server")
        httpd.serve_forever()
    
    if __name__ == "__main__":
        run_simple_server()
