import re
from urllib.parse import urlparse
import httpx

BRIDGE_DOMAINS = [
    "linktr.ee",
    "beacons.ai",
    "bio.site",
    "taplink.cc",
    "bento.me",
    "campsite.bio",
    "solo.to",
    "wa.me",
    "api.whatsapp.com",
    "forms.gle",
    "docs.google.com",
    "instabio.cc",
    "linkin.bio"
]

def detect_bridge_service(url: str) -> str:
    """Returns the bridge service name if url is a link-in-bio or WhatsApp link."""
    if not url:
        return ""
    url_lower = url.lower()
    for domain in BRIDGE_DOMAINS:
        if domain in url_lower:
            if "wa.me" in domain or "whatsapp" in domain:
                return "WhatsApp Link"
            elif "forms.gle" in domain or "google.com" in domain:
                return "Google Form"
            elif "linktr.ee" in domain:
                return "Linktree"
            return domain.capitalize()
    return ""

async def audit_url(url: str) -> dict:
    """
    Crawls and audits a website URL or ad destination.
    Identifies if it's a bridge link, broken, missing mobile viewport, or detects CMS.
    """
    if not url or not url.strip():
        return {
            "has_website": False,
            "url": "",
            "final_url": "",
            "is_bridge": False,
            "bridge_service": "",
            "status_code": 0,
            "ssl_secure": False,
            "detected_cms": "None",
            "has_viewport": False,
            "audit_issue": "No website found (Orders or bookings done via DM/calls)",
            "suggested_pitch_angle": "No_Website_DM_Orders"
        }

    url = url.strip()
    if not url.startswith("http://") and not url.startswith("https://"):
        url = "https://" + url

    # First check: Is it a bridge link?
    bridge = detect_bridge_service(url)
    if bridge:
        return {
            "has_website": True,
            "url": url,
            "final_url": url,
            "is_bridge": True,
            "bridge_service": bridge,
            "status_code": 200,
            "ssl_secure": True,
            "detected_cms": bridge,
            "has_viewport": True,
            "audit_issue": f"Ad links to {bridge} instead of a dedicated branded funnel",
            "suggested_pitch_angle": "Wasted_Ad_Linktree"
        }

    # Second check: Probe actual website
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, verify=False) as client:
            headers = {
                "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.5 Mobile/15E148 Safari/604.1"
            }
            response = await client.get(url, headers=headers)
            final_url = str(response.url)
            status_code = response.status_code
            html = response.text.lower()
            ssl_secure = final_url.startswith("https://")

            # Check if final redirected URL is a bridge link
            final_bridge = detect_bridge_service(final_url)
            if final_bridge:
                return {
                    "has_website": True,
                    "url": url,
                    "final_url": final_url,
                    "is_bridge": True,
                    "bridge_service": final_bridge,
                    "status_code": status_code,
                    "ssl_secure": ssl_secure,
                    "detected_cms": final_bridge,
                    "has_viewport": True,
                    "audit_issue": f"Redirects to {final_bridge} instead of a custom domain",
                    "suggested_pitch_angle": "Wasted_Ad_Linktree"
                }

            if status_code >= 400:
                return {
                    "has_website": True,
                    "url": url,
                    "final_url": final_url,
                    "is_bridge": False,
                    "bridge_service": "",
                    "status_code": status_code,
                    "ssl_secure": ssl_secure,
                    "detected_cms": "Broken",
                    "has_viewport": False,
                    "audit_issue": f"Broken page / Error {status_code} on mobile",
                    "suggested_pitch_angle": "Broken_Website"
                }

            # CMS Detection
            detected_cms = "Custom / Other"
            if "myshopify.com" in html or "cdn.shopify.com" in html or "shopify.theme" in html:
                detected_cms = "Shopify"
            elif "/wp-content/" in html or "/wp-includes/" in html or "wordpress" in html:
                detected_cms = "WordPress"
            elif "wix.com" in html or "static.wixstatic.com" in html:
                detected_cms = "Wix"
            elif "squarespace.com" in html:
                detected_cms = "Squarespace"
            elif "webflow.com" in html or "wf-site" in html:
                detected_cms = "Webflow"

            # Check mobile viewport
            has_viewport = "<meta name=\"viewport\"" in html or '<meta name=\'viewport\'' in html

            audit_issue = "Active site (Needs modern funnel & conversion optimization)"
            suggested_angle = "Funnel_Redesign"

            if not has_viewport:
                audit_issue = "Site lacks mobile viewport optimization (cuts off on phone)"
                suggested_angle = "Mobile_Unoptimized"
            elif not ssl_secure:
                audit_issue = "Site is not secure (missing SSL / HTTP)"
                suggested_angle = "Security_SSL"

            return {
                "has_website": True,
                "url": url,
                "final_url": final_url,
                "is_bridge": False,
                "bridge_service": "",
                "status_code": status_code,
                "ssl_secure": ssl_secure,
                "detected_cms": detected_cms,
                "has_viewport": has_viewport,
                "audit_issue": audit_issue,
                "suggested_pitch_angle": suggested_angle
            }

    except Exception as e:
        return {
            "has_website": True,
            "url": url,
            "final_url": url,
            "is_bridge": False,
            "bridge_service": "",
            "status_code": 0,
            "ssl_secure": False,
            "detected_cms": "Unreachable",
            "has_viewport": False,
            "audit_issue": "Site unreachable / connection timed out",
            "suggested_pitch_angle": "Broken_Website"
        }
