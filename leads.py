#!/usr/bin/env python3
"""
Local Business Lead Finder - Termux Optimized
Version: 1.0 (MVP)
Strategy: Based on LOCAL_BUSINESS_LEADS_STRATEGY.md
"""
import asyncio
import csv
import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import List, Optional

import aiohttp
import click
import requests
from bs4 import BeautifulSoup

# --- Configuration ---
GOOGLE_API_KEY = os.getenv("AIzaSyAC2QGhS_u2X4K6h1OL1wSL2caxaNDil6Y", "")
DEFAULT_RADIUS = 50000  # 50km

@dataclass
class BusinessLead:
    name: str
    address: str
    phone: str
    website: str
    rating: float
    review_count: int
    place_id: str
    
    # Analysis Results
    website_score: int = 0
    website_grade: str = "N/A"
    gbp_score: int = 0
    lead_quality_score: int = 0
    deal_value_estimate: str = "N/A"
    action_item: str = "REVIEW"
    gaps: List[str] = field(default_factory=list)

class WebsiteAnalyzer:
    """Lightweight website quality checker for Termux."""
    
    @staticmethod
    def analyze(url: str) -> dict:
        if not url or not url.startswith('http'):
            return {'score': 0, 'grade': 'CRITICAL', 'gaps': ['No website found']}
        
        score = 0
        gaps = []
        
        try:
            # Check HTTPS
            if url.startswith('https://'):
                score += 10
            else:
                gaps.append('No HTTPS (Security Risk)')
            
            # Fetch headers only for speed
            headers = {'User-Agent': 'Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36'}
            start_time = time.time()
            response = requests.get(url, headers=headers, timeout=5, allow_redirects=True)
            load_time = time.time() - start_time
            
            # Speed Check
            if load_time < 1.5:
                score += 8
            elif load_time < 3:
                score += 5
                gaps.append(f'Slow Load ({load_time:.1f}s)')
            else:
                gaps.append(f'Very Slow ({load_time:.1f}s)')
            
            # Mobile Responsiveness (Viewport check)
            if 'viewport' in response.text.lower():
                score += 10
            else:
                gaps.append('Not Mobile Responsive')
            
            # Basic SEO (Title Tag)
            soup = BeautifulSoup(response.text, 'html.parser')
            title = soup.find('title')
            if title and len(title.get_text()) > 30:
                score += 5
            else:
                gaps.append('Poor/Missing Title Tag')
                
        except Exception as e:
            gaps.append(f'Connection Error: {str(e)[:30]}')
            
        # Normalize Score to 100
        final_score = min(int((score / 33) * 100), 100)
        
        if final_score >= 80: grade = 'EXCELLENT'
        elif final_score >= 60: grade = 'GOOD'
        elif final_score >= 40: grade = 'FAIR'
        else: grade = 'POOR'
        
        return {'score': final_score, 'grade': grade, 'gaps': gaps}

class GooglePlacesEngine:
    """Handles Google Places API interactions."""
    
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://maps.googleapis.com/maps/api/place/textsearch/json"
        
    async def search(self, query: str, location: str, limit: int = 20) -> List[dict]:
        """Search for businesses using Google Places Text Search."""
        if not self.api_key:
            click.echo("❌ ERROR: Set GOOGLE_MAPS_API_KEY environment variable.")
            sys.exit(1)
            
        places = []
        next_page_token = None
        
        # Simple pagination loop
        for _ in range(5): # Max 5 pages
            params = {
                'query': f"{query} in {location}",
                'key': self.api_key,
                'radius': DEFAULT_RADIUS
            }
            if next_page_token:
                params['pagetoken'] = next_page_token
                
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(self.base_url, params=params) as resp:
                        data = await resp.json()
                        
                results = data.get('results', [])
                places.extend(results)
                
                if len(places) >= limit:
                    break
                    
                next_page_token = data.get('next_page_token')
                if not next_page_token:
                    break
                    
                # Google requires a short delay before using next_page_token
                await asyncio.sleep(2)
                
            except Exception as e:
                click.echo(f"⚠️ API Error: {e}")
                break
                
        return places[:limit]

class LeadScorer:
    """Implements the scoring logic from the Strategy Document."""
    
    @staticmethod
    def calculate(lead: BusinessLead) -> BusinessLead:
        # 1. Opportunity Score (0-40)
        opp_score = 0
        if lead.website_score < 40: opp_score += 15
        elif lead.website_score < 60: opp_score += 10
        
        # GBP Gap (Simulated based on review count/rating)
        if lead.review_count < 10: opp_score += 15
        elif lead.review_count < 50: opp_score += 10
        
        if lead.rating < 4.0: opp_score += 10
        
        # 2. Conversion Probability (0-30)
        conv_score = 0
        if lead.review_count > 20: conv_score += 10 # Active business
        if lead.rating > 4.0: conv_score += 10 # Good reputation
        if lead.phone: conv_score += 5 # Contactable
        
        # 3. Deal Value (0-30) - Simplified multiplier
        deal_score = 20 # Base value
        
        # Final Calculation
        total = opp_score + conv_score + deal_score
        lead.lead_quality_score = min(total, 100)
        
        # Determine Action
        if total >= 80: 
            lead.action_item = "CALL TODAY"
            lead.deal_value_estimate = "$2000-$5000/mo"
        elif total >= 60: 
            lead.action_item = "SCHEDULE CALL"
            lead.deal_value_estimate = "$1000-$2500/mo"
        elif total >= 40: 
            lead.action_item = "NURTURE"
            lead.deal_value_estimate = "$500-$1500/mo"
        else:
            lead.action_item = "SKIP"
            lead.deal_value_estimate = "<$500/mo"
            
        return lead

@click.command()
@click.argument('location')
@click.argument('industry')
@click.option('--limit', default=20, help='Max number of leads to find.')
@click.option('--output', default='leads.csv', help='Output CSV filename.')
@click.option('--api-key', envvar='GOOGLE_MAPS_API_KEY', help='Google Maps API Key.')
def main(location, industry, limit, output, api_key):
    """Local Business Lead Finder for Termux.
    
    Example: python3 leads.py Hyderabad plumbers --limit 10
    """
    if api_key:
        os.environ["GOOGLE_MAPS_API_KEY"] = api_key
        
    click.echo(f"🔍 Searching for {industry} in {location}...")
    
    # 1. Discovery
    engine = GooglePlacesEngine(os.getenv("GOOGLE_MAPS_API_KEY"))
    raw_places = asyncio.run(engine.search(industry, location, limit))
    
    if not raw_places:
        click.echo("❌ No results found. Check API Key or Query.")
        return
        
    click.echo(f"✅ Found {len(raw_places)} businesses. Analyzing...")
    
    leads = []
    for place in raw_places:
        # Extract basic data
        lead = BusinessLead(
            name=place.get('name', 'Unknown'),
            address=place.get('formatted_address', ''),
            phone=place.get('formatted_phone_number', ''),
            website=place.get('website', ''),
            rating=place.get('rating', 0),
            review_count=place.get('user_ratings_total', 0),
            place_id=place.get('place_id', '')
        )
        
        # 2. Website Analysis
        if lead.website:
            analysis = WebsiteAnalyzer.analyze(lead.website)
            lead.website_score = analysis['score']
            lead.website_grade = analysis['grade']
            lead.gaps.extend(analysis['gaps'])
        
        # 3. GBP Score (Simplified)
        # In a full version, this would check profile completeness via API
        lead.gbp_score = min(int((lead.review_count / 100) * 100), 100)
        
        # 4. Scoring
        lead = LeadScorer.calculate(lead)
        leads.append(lead)
        
    # Sort by Lead Quality Score
    leads.sort(key=lambda x: x.lead_quality_score, reverse=True)
    
    # 5. Export
    with open(output, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Rank', 'Name', 'Phone', 'Website', 'Rating', 'Reviews', 
                         'Web Score', 'Lead Score', 'Action', 'Est. Value', 'Gaps'])
        
        for i, lead in enumerate(leads, 1):
            writer.writerow([
                i, lead.name, lead.phone, lead.website, 
                lead.rating, lead.review_count,
                lead.website_score, lead.lead_quality_score,
                lead.action_item, lead.deal_value_estimate,
                "; ".join(lead.gaps)
            ])
            
    click.echo(f"\n📊 Results saved to {output}")
    click.echo(f"🏆 Top Lead: {leads[0].name} (Score: {leads[0].lead_quality_score})")
    click.echo(f"💡 Action: {leads[0].action_item}")

if __name__ == '__main__':
    main()
