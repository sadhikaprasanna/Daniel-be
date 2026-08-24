from typing import Any, Dict
import io
import os

from fastapi import APIRouter, File, HTTPException, UploadFile
import google.generativeai as genai  # TODO: migrate to google-genai

from controllers.resource_controller import create_resource

router = APIRouter(prefix="/upload", tags=["upload"])

# Configure Gemini API
GEMINI_API_KEY = "AIzaSyAGuNuGDjreBzqL80iYT7bXLipobNtkJ_U"
if GEMINI_API_KEY and GEMINI_API_KEY != "YOUR_GEMINI_API_KEY_HERE":
    genai.configure(api_key=GEMINI_API_KEY)


def find_text_location(excerpt: str, page_texts: list) -> Dict[str, Any]:
    """
    Find the page number and line number where the excerpt appears.
    Returns dict with page_number, line_number, and context.
    """
    # Clean up the excerpt for better matching
    excerpt_clean = excerpt.strip().lower()
    excerpt_words = excerpt_clean.split()[:10]  # Use first 10 words for matching
    search_phrase = " ".join(excerpt_words)
    
    for page_info in page_texts:
        page_num = page_info['page_number']
        page_text = page_info['text']
        page_text_lower = page_text.lower()
        
        # Try to find the excerpt in this page
        if search_phrase in page_text_lower:
            # Find the position
            pos = page_text_lower.find(search_phrase)
            
            # Count line number (approximate)
            lines_before = page_text[:pos].count('\n')
            line_number = lines_before + 1
            
            # Extract context (surrounding text)
            context_start = max(0, pos - 100)
            context_end = min(len(page_text), pos + len(search_phrase) + 100)
            context = page_text[context_start:context_end].strip()
            
            # If context starts mid-sentence, find the sentence start
            if context_start > 0:
                sentence_start = context.find('. ')
                if sentence_start != -1:
                    context = context[sentence_start + 2:]
            
            return {
                'page_number': page_num,
                'line_number': line_number,
                'context': context,
                'found': True
            }
    
    # If not found, return first page as default
    return {
        'page_number': 1,
        'line_number': 1,
        'context': excerpt,
        'found': False
    }


async def analyze_contract_with_ai(filename: str, content: bytes) -> Dict[str, Any]:
    """
    Analyze the uploaded contract file and extract key information using Gemini AI.
    """
    # Extract text content and page count
    text_content = ""
    page_count = 1
    page_texts = []  # Store text per page for location tracking
    
    try:
        # Try to extract PDF content if it's a PDF file
        if filename.lower().endswith('.pdf'):
            try:
                from pypdf import PdfReader
                pdf_file = io.BytesIO(content)
                pdf_reader = PdfReader(pdf_file)
                page_count = len(pdf_reader.pages)
                
                # Extract text from all pages and store separately
                for page_num, page in enumerate(pdf_reader.pages, start=1):
                    page_text = page.extract_text()
                    page_texts.append({
                        'page_number': page_num,
                        'text': page_text
                    })
                
                text_content = "\n".join([p['text'] for p in page_texts])
                
                print(f"PDF Analysis: {filename} has {page_count} pages, extracted {len(text_content)} characters")
            except Exception as pdf_error:
                print(f"PDF extraction failed: {pdf_error}, falling back to basic text extraction")
                text_content = content.decode('utf-8', errors='ignore')
                page_texts = [{'page_number': 1, 'text': text_content}]
        else:
            text_content = content.decode('utf-8', errors='ignore')
            page_texts = [{'page_number': 1, 'text': text_content}]
    except Exception:
        text_content = f"Binary file: {filename}"
        page_texts = [{'page_number': 1, 'text': text_content}]
    
    # Calculate basic metrics if page count wasn't extracted from PDF
    if page_count == 1 and not filename.lower().endswith('.pdf'):
        word_count = len(text_content.split())
        page_count = max(1, word_count // 300)
    
    # Initialize default values
    summary = "Contract analysis in progress."
    risk_score = 50
    clauses = []
    
    # Use Gemini API if configured
    if GEMINI_API_KEY and GEMINI_API_KEY != "YOUR_GEMINI_API_KEY_HERE":
        try:
            model = genai.GenerativeModel('gemini-1.5-flash')
            
            # Generate comprehensive summary
            summary_prompt = f"""Analyze this legal contract and provide a comprehensive summary in 3-4 sentences. 
Focus on the key terms, obligations, risks, and important clauses. Be specific and professional.

Contract text:
{text_content[:16000]}"""  # Increased to 16000 chars for better coverage
            
            summary_response = model.generate_content(summary_prompt)
            summary = summary_response.text.strip()
            
            # Generate risk analysis
            risk_prompt = f"""Analyze this legal contract and provide:
1. An overall risk score from 0-100 (where 100 is highest risk)
2. List of high-risk clauses with their categories
3. List of medium-risk clauses with their categories
4. List of low-risk clauses with their categories

IMPORTANT: If this document is ABOUT high-risk clauses or discusses risk extensively, assign a HIGH risk score (70-90).
Documents that describe risky situations, even if they are informational, should be flagged as high-risk.

Format your response as JSON with this structure:
{{
  "riskScore": <number>,
  "clauses": [
    {{
      "title": "<clause title>",
      "category": "<Liability|Term|Indemnity|Confidentiality|Jurisdiction|General>",
      "risk": "<high|medium|low>",
      "excerpt": "<brief excerpt from contract>",
      "suggestion": "<actionable suggestion>"
    }}
  ]
}}

Contract text:
{text_content[:16000]}"""
            
            risk_response = model.generate_content(risk_prompt)
            risk_text = risk_response.text.strip()
            
            # Parse JSON response
            import json
            import re
            
            # Extract JSON from markdown code blocks if present
            json_match = re.search(r'```json\s*(.*?)\s*```', risk_text, re.DOTALL)
            if json_match:
                risk_text = json_match.group(1)
            
            try:
                risk_data = json.loads(risk_text)
                risk_score = risk_data.get("riskScore", 50)
                clauses = risk_data.get("clauses", [])
                
                # Add IDs to clauses
                for i, clause in enumerate(clauses):
                    clause["id"] = f"cl-{i+1}"
                    
                    # Find location for this clause
                    if clause.get("excerpt"):
                        location = find_text_location(clause["excerpt"], page_texts)
                        clause["page_number"] = location['page_number']
                        clause["line_number"] = location['line_number']
                        clause["context"] = location['context']
                    else:
                        clause["page_number"] = 1
                        clause["line_number"] = 1
                        clause["context"] = ""
                    
            except json.JSONDecodeError:
                # Fallback to keyword-based analysis
                risk_score, clauses = fallback_analysis(text_content, page_texts)
                
        except Exception as e:
            print(f"Gemini API error: {e}")
            # Fallback to keyword-based analysis
            risk_score, clauses, summary = fallback_analysis_with_summary(text_content, page_texts)
    else:
        # Fallback to keyword-based analysis if no API key
        risk_score, clauses, summary = fallback_analysis_with_summary(text_content, page_texts)
    
    return {
        "riskScore": risk_score,
        "pages": page_count,
        "summary": summary,
        "clauses": clauses,
        "analyzed": True
    }


def fallback_analysis_with_summary(text_content: str, page_texts: list) -> tuple[int, list, str]:
    """Fallback analysis with summary generation"""
    risk_score, clauses = fallback_analysis(text_content, page_texts)
    
    # Generate summary
    risk_level = "high" if risk_score > 60 else "medium" if risk_score > 35 else "low"
    summary = f"This contract has been analyzed and assigned a {risk_level} risk score of {risk_score}/100. "
    
    if risk_score > 60:
        summary += "Several high-risk clauses require immediate attention, particularly around liability and indemnification. "
    elif risk_score > 35:
        summary += "The contract contains moderate risk elements that should be reviewed carefully. "
    else:
        summary += "The contract appears relatively standard with manageable risk levels. "
    
    summary += f"A total of {len(clauses)} key clauses have been identified for review. "
    summary += "Recommended actions include legal review of liability caps, confidentiality terms, and termination provisions."
    
    return risk_score, clauses, summary


def fallback_analysis(text_content: str, page_texts: list) -> tuple[int, list]:
    """Fallback keyword-based analysis when Gemini API is not available"""
    risk_keywords = {
        'critical': ['unlimited', 'perpetual', 'irrevocable', 'uncapped', 'unilateral', 'critical', 'existential', 
                     'unlimited liability', 'unlimited indemnification', 'perpetual duration', 'auto-renewal',
                     'automatic termination', 'no cap', 'without limit', 'in perpetuity', 'severe', 'catastrophic'],
        'high': ['liability', 'indemnify', 'indemnification', 'terminate', 'termination', 'breach', 'penalty', 
                 'damages', 'force majeure', 'governing law', 'jurisdiction', 'arbitration', 'confidential',
                 'non-compete', 'intellectual property', 'warranty', 'representation', 'material breach',
                 'high risk', 'significant risk', 'substantial risk', 'major risk'],
        'medium': ['obligation', 'warranty', 'confidential', 'dispute', 'arbitration', 'amendment',
                   'modification', 'notice', 'consent', 'approval', 'medium risk', 'moderate risk'],
        'low': ['notice', 'amendment', 'assignment', 'governing law', 'entire agreement', 'severability',
                'low risk', 'minimal risk']
    }
    
    text_lower = text_content.lower()
    risk_score = 20  # Lower base score to allow for proper scaling
    
    # Count occurrences by category
    critical_count = 0
    high_count = 0
    medium_count = 0
    
    # Weight critical keywords heavily
    for keyword in risk_keywords['critical']:
        count = text_lower.count(keyword)
        if count > 0:
            critical_count += count
            risk_score += count * 12  # 12 points per critical keyword
    
    # High risk keywords
    for keyword in risk_keywords['high']:
        count = text_lower.count(keyword)
        if count > 0:
            high_count += count
            risk_score += count * 6  # 6 points per high-risk keyword
    
    # Medium risk keywords
    for keyword in risk_keywords['medium']:
        count = text_lower.count(keyword)
        if count > 0:
            medium_count += count
            risk_score += count * 2  # 2 points per medium-risk keyword
    
    # Bonus for documents ABOUT risk (meta-analysis)
    # If the document discusses risk extensively, it's likely describing risky situations
    if 'risk' in text_lower:
        risk_mentions = text_lower.count('risk')
        if risk_mentions > 10:  # Document heavily discusses risk
            risk_score += min(risk_mentions * 2, 30)  # Up to 30 bonus points
    
    # Cap at 95 to leave room for truly extreme cases
    risk_score = min(risk_score, 95)
    
    clauses = []
    clause_counter = 1
    
    # Helper function to create clause with location
    def create_clause(title: str, category: str, risk: str, excerpt: str, suggestion: str) -> dict:
        nonlocal clause_counter
        location = find_text_location(excerpt, page_texts)
        clause = {
            "id": f"cl-{clause_counter}",
            "title": title,
            "category": category,
            "risk": risk,
            "excerpt": excerpt,
            "suggestion": suggestion,
            "page_number": location['page_number'],
            "line_number": location['line_number'],
            "context": location['context']
        }
        clause_counter += 1
        return clause
    
    # Detect critical risk clauses
    if any(keyword in text_lower for keyword in ['unlimited liability', 'unlimited indemnification', 'uncapped', 'no cap', 'without limit']):
        clauses.append(create_clause(
            "Unlimited Liability Exposure",
            "Liability",
            "high",
            "The document contains references to unlimited or uncapped liability provisions.",
            "Negotiate a reasonable liability cap tied to contract value or implement mutual liability limitations."
        ))
    
    if any(keyword in text_lower for keyword in ['perpetual', 'in perpetuity', 'indefinite', 'perpetual duration']):
        clauses.append(create_clause(
            "Perpetual Obligations",
            "Term",
            "high",
            "Perpetual or indefinite duration obligations identified.",
            "Limit obligation duration to a specific term (e.g., 2-5 years) with clear termination rights."
        ))
    
    if 'irrevocable' in text_lower:
        clauses.append(create_clause(
            "Irrevocable Commitments",
            "General",
            "high",
            "Document contains irrevocable commitments that cannot be reversed.",
            "Negotiate for revocability under certain conditions or time limits."
        ))
    
    # Check for high-risk content
    if critical_count > 5 or high_count > 15:
        clauses.append(create_clause(
            "High-Risk Content Detected",
            "General",
            "high",
            f"Document contains {critical_count} critical and {high_count} high-risk indicators.",
            "Comprehensive legal review required before proceeding. Consider risk mitigation strategies."
        ))
    
    if 'liability' in text_lower or 'indemnif' in text_lower:
        clauses.append(create_clause(
            "Indemnification and Liability Provisions",
            "Liability",
            "high" if risk_score > 60 else "medium",
            "The liability and indemnification provisions require careful review for potential exposure.",
            "Ensure liability caps are mutual, reasonable, and exclude consequential damages."
        ))
    
    if 'confidential' in text_lower:
        clauses.append(create_clause(
            "Confidentiality Obligations",
            "Confidentiality",
            "medium",
            "Confidentiality terms define information protection requirements.",
            "Ensure the confidentiality period aligns with business needs and includes proper carve-outs."
        ))
    
    if 'terminate' in text_lower or 'termination' in text_lower:
        clauses.append(create_clause(
            "Termination Provisions",
            "Term",
            "medium" if risk_score > 50 else "low",
            "Termination provisions outline exit conditions and notice periods.",
            "Verify notice period is reasonable and termination rights are mutual."
        ))
    
    if 'intellectual property' in text_lower or ' ip ' in text_lower or 'patent' in text_lower or 'copyright' in text_lower:
        clauses.append(create_clause(
            "Intellectual Property Rights",
            "IP",
            "high" if 'assignment' in text_lower else "medium",
            "Intellectual property ownership and licensing terms identified.",
            "Ensure background IP is protected and work product ownership is clearly defined."
        ))
    
    if 'breach' in text_lower or 'penalty' in text_lower or 'damages' in text_lower:
        clauses.append(create_clause(
            "Breach and Penalty Provisions",
            "Liability",
            "high" if risk_score > 60 else "medium",
            "Breach and penalty provisions may impose significant financial obligations.",
            "Review penalty amounts and ensure they are proportionate and capped."
        ))
    
    if not clauses:
        clauses.append(create_clause(
            "General Terms",
            "General",
            "low",
            "Standard contractual provisions identified.",
            "Review all terms carefully before signing."
        ))
    
    return risk_score, clauses


@router.post("/analyze")
async def upload_and_analyze(file: UploadFile = File(...)):
    """
    Upload a contract file and analyze it with AI.
    Returns the created contract with analysis results.
    """
    try:
        # Validate file
        if not file.filename:
            raise HTTPException(status_code=400, detail="No file provided")
        
        # Read file content
        content = await file.read()
        
        if len(content) == 0:
            raise HTTPException(status_code=400, detail="File is empty")
        
        if len(content) > 50 * 1024 * 1024:  # 50 MB limit
            raise HTTPException(status_code=400, detail="File size exceeds 50 MB limit")
        
        # Perform AI analysis
        analysis = await analyze_contract_with_ai(file.filename, content)
        
        # Extract contract name from filename
        contract_name = file.filename.rsplit('.', 1)[0]
        
        # Create contract with analysis results
        contract_data = {
            "name": contract_name,
            "counterparty": "To Be Determined",
            "type": "Uploaded Contract",
            "status": "review",
            "uploadedAt": None,  # Will use server timestamp
            "value": "Under Review",
            "riskScore": analysis["riskScore"],
            "pages": analysis["pages"],
            "summary": analysis["summary"],
            "clauses": analysis["clauses"],
            "filename": file.filename,
            "filesize": len(content)
        }
        
        # Store in database using analyzed_contracts table
        result = await create_resource("analyzed_contracts", contract_data)
        
        return result
        
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to analyze contract: {str(exc)}")
