
import google.generativeai as genai
import json
import base64
import os
import logging
import re
from .config import GEMINI_API_KEY

# Configure logging
logger = logging.getLogger(__name__)

# Configure Gemini
if GEMINI_API_KEY:
    genai.configure(api_key=GEMINI_API_KEY)
    model = genai.GenerativeModel('gemini-2.5-flash') # Using flash for speed
else:
    model = None

async def evaluate_writing(essay_text):
    if not model:
        return fallback_writing_eval(essay_text)
    
    prompt = f"""
    You are an IELTS examiner. Evaluate this Writing Task 2 essay.
    CRITICAL INSTRUCTION: ALL TEXT FIELDS (feedback, strengths, improvements, errors rule) MUST BE WRITTEN ENTIRELY IN RUSSIAN.
    ANTI-CHEAT RULE: If the essay is NOT in English, is complete gibberish (e.g., "dfasdf"), or is blatantly off-topic, YOU MUST assign band_score: 0.0, authenticity: "suspicious", and explain the reason in Russian in the "feedback" field.
    Provide at least 3 distinct errors with corrections if the score is below 9.0 and > 0.0.
    Return ONLY valid JSON, no markdown, no explanation outside JSON.

    Essay: {essay_text}

    Return:
    {{
      "band_score": 6.5,
      "grammar_score": 6.0,
      "vocabulary_score": 6.5,
      "coherence_score": 7.0,
      "errors": [
        {{"original": "...", "corrected": "...", "rule": "..."}}
      ],
      "strengths": ["..."],
      "improvements": ["..."],
      "feedback": "2-3 sentence overall feedback",
      "authenticity": "natural",
      "word_count": {len(essay_text.split())}
    }}
    authenticity must be one of: natural, suspicious, ai_generated
    """
    
    try:
        response = model.generate_content(
            prompt,
            generation_config={"response_mime_type": "application/json"}
        )
        text = response.text.strip()
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            text = match.group(0)
        return json.loads(text, strict=False)
    except Exception as e:
        logger.error(f"Gemini Writing Error: {e}")
        return fallback_writing_eval(essay_text)

async def evaluate_speaking(task_text, audio_data_base64):
    if not model:
        return fallback_speaking_eval()
    
    prompt = f"""
    You are an IELTS Speaking examiner. Evaluate this spoken response.
    Task given to candidate: {task_text}
    CRITICAL INSTRUCTION: ALL TEXT FIELDS (feedback, strengths, improvements) MUST BE WRITTEN ENTIRELY IN RUSSIAN.
    Return ONLY valid JSON.

    {{
      "pronunciation_score": 6.5,
      "fluency_score": 6.0,
      "grammar_score": 6.5,
      "vocabulary_score": 6.0,
      "overall_score": 6.25,
      "fluency_type": "spontaneous",
      "feedback": "2-3 sentence feedback",
      "strengths": ["..."],
      "improvements": ["..."]
    }}
    fluency_type must be: spontaneous or reading_aloud
    If reading_aloud, reduce fluency_score by 1.5 points automatically.
    """
    
    try:
        content_parts = [prompt]
        if audio_data_base64:
            content_parts.append({
                "mime_type": "audio/ogg",
                "data": audio_data_base64
            })
            
        response = model.generate_content(
            content_parts,
            generation_config={"response_mime_type": "application/json"}
        )
        text = response.text.strip()
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            text = match.group(0)
        return json.loads(text, strict=False)
    except Exception as e:
        logger.error(f"Gemini Speaking Error: {e}")
        return fallback_speaking_eval()

def fallback_writing_eval(text):
    return {
        "band_score": 6.0,
        "grammar_score": 6.0,
        "vocabulary_score": 6.0,
        "coherence_score": 6.0,
        "errors": [],
        "strengths": ["Clear response"],
        "improvements": ["Work on grammar"],
        "feedback": "Your essay is well-structured but needs more complex vocabulary.",
        "authenticity": "natural",
        "word_count": len(text.split())
    }

def fallback_speaking_eval():
    return {
        "pronunciation_score": 6.0,
        "fluency_score": 6.0,
        "grammar_score": 6.0,
        "vocabulary_score": 6.0,
        "overall_score": 6.0,
        "fluency_type": "spontaneous",
        "feedback": "Good effort, keep practicing your pronunciation.",
        "strengths": ["Fluency"],
        "improvements": ["Pronunciation"]
    }
