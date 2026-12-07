"""Load FICTIONAL demo leads, for trying the dashboard without real data.

Every business, handle and link below is made up (".example" domains, "demo_" handles,
555 numbers), so nobody real gets contacted from a demo.
    ./venv/bin/python seed_leads.py
"""
import asyncio

from app.database import init_db
from app.services.lead_service import create_lead

NOTE = "Source: fictional demo data (not a real business)"

SAMPLE_LEADS = [
    {"business_name": "Demo Glow Aesthetics", "ig_handle": "demo_glow_aesthetics", "whatsapp_phone": "13055550192",
     "website_url": "https://glow-aesthetics.example", "country": "US", "city": "Miami",
     "niche": "MedSpa / Aesthetics", "audit_issue": "Ad traffic goes to a Linktree page"},
    {"business_name": "Demo Apex Roofing", "ig_handle": "demo_apex_roofing", "whatsapp_phone": "12145550143",
     "website_url": "https://apex-roofing.example", "country": "US", "city": "Dallas",
     "niche": "High-Ticket Home Services", "audit_issue": "No instant quote form on mobile"},
    {"business_name": "Demo Velvet Boutique", "ig_handle": "demo_velvet_boutique", "whatsapp_phone": "",
     "website_url": "", "country": "GB", "city": "London",
     "niche": "Retail & Boutiques", "audit_issue": "No website: orders taken by DM"},
    {"business_name": "Demo Smile Studio", "ig_handle": "demo_smile_studio", "whatsapp_phone": "",
     "website_url": "https://smile-studio.example", "country": "AE", "city": "Dubai",
     "niche": "Dental", "audit_issue": "Ad links straight to WhatsApp"},
    {"business_name": "Demo Ceylon Gems", "ig_handle": "demo_ceylon_gems", "whatsapp_phone": "",
     "website_url": "", "country": "LK", "city": "Kandy",
     "niche": "Jewellery", "audit_issue": "No online catalogue; prices quoted over WhatsApp"},
    {"business_name": "Demo Laser Lounge", "ig_handle": "demo_laser_lounge", "whatsapp_phone": "",
     "website_url": "https://laser-lounge.example", "country": "AU", "city": "Sydney",
     "niche": "MedSpa / Aesthetics", "audit_issue": "Booking link goes to a bio.site page"},
]


async def seed():
    init_db()
    for item in SAMPLE_LEADS:
        lead_id = await create_lead({**item, "custom_notes": NOTE, "has_active_ads": False})
        print(f"Created demo lead #{lead_id}: {item['business_name']}")


if __name__ == "__main__":
    asyncio.run(seed())
