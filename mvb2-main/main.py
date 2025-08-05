from fastapi import FastAPI, File, UploadFile, HTTPException, Form
import firebase_admin
from firebase_admin import credentials, firestore, storage
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
import os
from dotenv import load_dotenv
import PyPDF2
import io
import json
import re
import cohere
import uuid
import time
import shutil
from typing import List, Dict, Optional
from pydantic import BaseModel
from assessment_cache import (
    get_cached_assessment, 
    cache_assessment, 
    get_predefined_assessment,
    get_video_recommendations
)

# Import Firebase user registration helper
from firebase_user_utils import register_user_if_not_exists

from fastapi import Body

# Init FastAPI
app = FastAPI(title="Resume Skill Extractor & Assessment System", version="2.0.0")

@app.post("/register_user")
async def register_user(email: str = Body(...), password: str = Body(...), name: str = Body(None), age: int = Body(None), gender: str = Body(None), location: str = Body(None)):
    """
    Register a new user in Firebase Auth (if not present) and store their data in Firestore.
    """
    user_data = {
        "name": name,
        "email": email,
        "age": age,
        "gender": gender,
        "location": location
    }
    result = register_user_if_not_exists(email, password, user_data)
    if "error" in result:
        raise HTTPException(status_code=500, detail=result["error"])
    return {"success": True, **result}


# Load .env
load_dotenv()

# Initialize Firebase Admin SDK
FIREBASE_CRED_PATH = os.path.join(os.path.dirname(__file__), 'serviceAccountKey.json')
if not firebase_admin._apps:
    cred = credentials.Certificate(FIREBASE_CRED_PATH)
    firebase_admin.initialize_app(cred, {
        'storageBucket': f"{cred.project_id}.appspot.com"
    })
    print("✅ Firebase Admin initialized successfully")
firestore_db = firestore.client()
bucket = storage.bucket()

# Configure Cohere AI
cohere_key = os.getenv("COHERE_API_KEY")
if cohere_key:
    cohere_client = cohere.Client(cohere_key)
    print("✅ Cohere AI configured successfully")
else:
    print("⚠️ No Cohere API key found - assessment features will be limited")
    cohere_client = None

# CORS settings (for frontend access)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Pydantic models for request/response
class UserData(BaseModel):
    name: str
    email: str
    age: Optional[int] = None
    gender: Optional[str] = None
    location: Optional[str] = None
    resume_details: Optional[dict] = None  # Extracted resume details
    resume_url: Optional[str] = None  # Link to resume in Firebase Storage

class AssessmentRequest(BaseModel):
    skills: List[str]
    difficulty: str = "intermediate"  # beginner, intermediate, advanced

class AssessmentSubmission(BaseModel):
    assessment_id: str
    answers: Dict[str, str]
    skills: List[str]
    questions: List[Dict]
    time_taken: Optional[int] = None # in minutes

class AssessmentResult(BaseModel):
    assessment_id: str
    score: float
    weak_skills: List[str]
    recommendations: List[Dict[str, str]]

def extract_text_from_pdf(pdf_content):
    """Extract text from PDF content"""
    try:
        pdf_file = io.BytesIO(pdf_content)
        pdf_reader = PyPDF2.PdfReader(pdf_file)
        text = ""
        for page in pdf_reader.pages:
            text += page.extract_text() + "\n"
        return text
    except Exception as e:
        print(f"Error extracting PDF text: {e}")
        return ""

def extract_text_from_txt(content):
    """Extract text from TXT content"""
    try:
        return content.decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"Error extracting TXT text: {e}")
        return ""

def extract_skills_locally(text):
    """Extract skills using local pattern matching"""
    print("🔧 Using local skill extraction")
    
    # Common technical skills patterns
    skill_patterns = {
        'programming_languages': [
            'python', 'javascript', 'java', 'c++', 'c#', 'php', 'ruby', 'go', 'rust', 'swift',
            'kotlin', 'typescript', 'scala', 'r', 'matlab', 'perl', 'shell', 'bash', 'powershell',
            'sql', 'mysql', 'postgresql', 'mongodb', 'redis', 'sqlite', 'oracle', 'sql server'
        ],
        'web_technologies': [
            'html', 'css', 'react', 'angular', 'vue', 'node.js', 'express', 'django', 'flask',
            'spring', 'laravel', 'bootstrap', 'jquery', 'sass', 'less', 'webpack', 'babel',
            'reactjs', 'react.js', 'nodejs', 'node.js'
        ],
        'databases': [
            'mysql', 'postgresql', 'mongodb', 'redis', 'sqlite', 'oracle', 'sql server',
            'elasticsearch', 'cassandra', 'dynamodb', 'firebase', 'sql'
        ],
        'cloud_devops': [
            'aws', 'azure', 'gcp', 'docker', 'kubernetes', 'jenkins', 'git', 'github', 'gitlab',
            'terraform', 'ansible', 'chef', 'puppet', 'nagios', 'prometheus', 'grafana'
        ],
        'data_ai': [
            'machine learning', 'deep learning', 'tensorflow', 'pytorch', 'scikit-learn',
            'pandas', 'numpy', 'matplotlib', 'seaborn', 'jupyter', 'tableau', 'power bi'
        ],
        'mobile': [
            'android', 'ios', 'react native', 'flutter', 'xamarin', 'cordova', 'ionic'
        ]
    }
    
    found_skills = set()
    text_lower = text.lower()
    
    # Search for skills in text
    for category, skills in skill_patterns.items():
        for skill in skills:
            # Use word boundaries to avoid partial matches
            # Handle special characters properly
            skill_lower = skill.lower()
            if skill_lower in ['c++', 'c#']:
                pattern = r'\b' + re.escape(skill_lower) + r'\b'
            else:
                pattern = r'\b' + re.escape(skill_lower) + r'\b'
            if re.search(pattern, text_lower):
                # Capitalize properly
                if skill.lower() in ['c++', 'c#']:
                    found_skills.add(skill.upper())
                elif skill.lower() == 'node.js':
                    found_skills.add('Node.js')
                elif skill.lower() == 'machine learning':
                    found_skills.add('Machine Learning')
                elif skill.lower() == 'deep learning':
                    found_skills.add('Deep Learning')
                elif skill.lower() == 'sql':
                    found_skills.add('SQL')
                elif skill.lower() == 'javascript':
                    found_skills.add('JavaScript')
                elif skill.lower() == 'react':
                    found_skills.add('React')
                elif skill.lower() == 'reactjs':
                    found_skills.add('React')
                elif skill.lower() == 'react.js':
                    found_skills.add('React')
                elif skill.lower() == 'nodejs':
                    found_skills.add('Node.js')
                else:
                    found_skills.add(skill.title())
    
    # Convert to sorted list
    skills_list = sorted(list(found_skills))
    print(f"🎯 Local extraction found {len(skills_list)} skills:")
    for i, skill in enumerate(skills_list):
        print(f"  {i+1}. '{skill}'")
    
    return skills_list

def generate_assessment_with_cohere(skills: List[str], difficulty: str = "intermediate") -> Dict:
    """Generate assessment using optimized approach (cache + predefined + AI fallback)"""
    
    # For single skill assessments, try optimized approaches first
    if len(skills) == 1:
        skill = skills[0]
        
        # 1. Check cache first (fastest)
        cached = get_cached_assessment(skill, difficulty)
        if cached:
            print(f"⚡ Using cached assessment for {skill}")
            return cached
        
        # 2. Try predefined assessment (fast)
        predefined = get_predefined_assessment(skill)
        if predefined:
            print(f"📚 Using predefined assessment for {skill}")
            assessment_data = {
                "assessment_id": f"predef_{skill.lower()}_{uuid.uuid4().hex[:8]}",
                "title": f"{skill} Skills Assessment",
                "difficulty": difficulty,
                "skills_tested": skills,
                "questions": predefined["questions"],
                "created_at": int(time.time()),
                "source": "predefined"
            }
            # Cache the predefined assessment
            cache_assessment(skill, difficulty, assessment_data)
            return assessment_data
    
    # 3. Fallback to AI generation (slower but more flexible)
    if not cohere_client:
        raise Exception("Cohere AI is required for assessment generation. Please configure a valid API key.")
    
    try:
        print(f"🤖 Generating AI assessment for {len(skills)} skills...")
        prompt = f"""
Create a technical skills assessment with {min(len(skills), 5)} multiple-choice questions for these skills: {', '.join(skills)}.
Difficulty level: {difficulty}

Return a JSON object in this exact format:
{{
  "assessment_id": "unique_id",
  "title": "Technical Skills Assessment", 
  "difficulty": "{difficulty}",
  "skills_tested": {skills},
  "questions": [
    {{
      "id": "q1",
      "skill": "{skills[0] if skills else 'programming'}",
      "question": "What is the primary purpose of {skills[0] if skills else 'programming'}?",
      "options": [
        "Option A: Web development and user interfaces",
        "Option B: Data analysis and processing", 
        "Option C: System programming and performance",
        "Option D: All of the above applications"
      ],
      "correct_answer": "Option D: All of the above applications",
      "explanation": "This technology can be used across multiple domains in software development"
    }}
  ]
}}

Generate {min(len(skills), 5)} questions total. Each question must have exactly 4 options in the format "Option X: Description". Return ONLY the JSON object, no other text.
        """
        
        response = cohere_client.generate(
            model="command",
            prompt=prompt,
            max_tokens=1000,
            temperature=0.7
        )
        
        # Parse the response
        assessment_text = response.generations[0].text.strip()
        print(f"[Cohere raw output] {assessment_text}")

        # Try to extract JSON from the response robustly
        try:
            # Find JSON in the response
            start_idx = assessment_text.find('{')
            end_idx = assessment_text.rfind('}') + 1
            if start_idx != -1 and end_idx != 0:
                json_str = assessment_text[start_idx:end_idx]
                assessment_data = json.loads(json_str)
            else:
                raise Exception("No JSON found in response")
        except Exception as e:
            # If JSON parsing fails, create a structured response
            print(f"⚠️ JSON parsing failed: {e}\nCreating structured assessment from: {assessment_text[:100]}...")
            assessment_data = create_structured_assessment(skills, difficulty, assessment_text)

        # Validate the structure of the assessment_data
        valid = (
            isinstance(assessment_data, dict)
            and isinstance(assessment_data.get("questions"), list)
            and all(
                isinstance(q, dict) and
                "id" in q and "skill" in q and "question" in q and "options" in q and "correct_answer" in q
                for q in assessment_data.get("questions", [])
            )
        )
        if not valid:
            print("[Warning] Assessment data structure invalid. Falling back to structured assessment.")
            assessment_data = create_structured_assessment(skills, difficulty, assessment_text)

        # Add timestamp and source
        assessment_data["created_at"] = int(time.time())
        assessment_data["source"] = "ai_generated"

        # Cache AI-generated assessments
        if len(skills) == 1:
            cache_assessment(skills[0], difficulty, assessment_data)

        print(f"[Final assessment object] {json.dumps(assessment_data, indent=2)[:500]} ...")
        print(f"✅ Generated AI assessment for {len(skills)} skills")
        return assessment_data
        
    except Exception as e:
        print(f"❌ Error generating assessment: {e}")
        # Fallback to structured assessment
        return create_structured_assessment(skills, difficulty, f"Assessment for {', '.join(skills)}")

def create_structured_assessment(skills: List[str], difficulty: str, response_text: str) -> Dict:
    """Create structured assessment with proper multiple-choice format"""
    import uuid
    
    # Enhanced pre-defined questions for common skills with proper option format
    skill_questions = {
        "JavaScript": {
            "question": "What is the correct way to declare a variable in JavaScript?",
            "options": [
                "Option A: var x = 5;",
                "Option B: variable x = 5;",
                "Option C: v x = 5;",
                "Option D: declare x = 5;"
            ],
            "correct_answer": "Option A: var x = 5;",
            "explanation": "var is the traditional way to declare variables in JavaScript"
        },
        "Python": {
            "question": "Which of the following is used to create a list in Python?",
            "options": [
                "Option A: []",
                "Option B: ()",
                "Option C: {}",
                "Option D: <>"
            ],
            "correct_answer": "Option A: []",
            "explanation": "Square brackets [] are used to create lists in Python"
        },
        "Java": {
            "question": "What is the main method signature in Java?",
            "options": [
                "Option A: public static void main(String[] args)",
                "Option B: public void main(String[] args)",
                "Option C: static void main(String[] args)",
                "Option D: public static main(String[] args)"
            ],
            "correct_answer": "Option A: public static void main(String[] args)",
            "explanation": "The main method must be public, static, and return void"
        },
        "React": {
            "question": "What hook is used to manage state in functional components?",
            "options": [
                "Option A: useState",
                "Option B: useEffect",
                "Option C: useContext",
                "Option D: useReducer"
            ],
            "correct_answer": "Option A: useState",
            "explanation": "useState is the primary hook for managing state in functional components"
        },
        "SQL": {
            "question": "Which SQL command is used to retrieve data from a database?",
            "options": [
                "Option A: SELECT",
                "Option B: INSERT",
                "Option C: UPDATE",
                "Option D: DELETE"
            ],
            "correct_answer": "Option A: SELECT",
            "explanation": "SELECT is used to retrieve data from database tables"
        },
        "Node.js": {
            "question": "What is Node.js primarily used for?",
            "options": [
                "Option A: Server-side JavaScript development",
                "Option B: Client-side styling",
                "Option C: Database management",
                "Option D: Image processing"
            ],
            "correct_answer": "Option A: Server-side JavaScript development",
            "explanation": "Node.js is a runtime environment for executing JavaScript on the server side"
        },
        "HTML": {
            "question": "Which HTML tag is used to create a hyperlink?",
            "options": [
                "Option A: <a>",
                "Option B: <link>",
                "Option C: <href>",
                "Option D: <url>"
            ],
            "correct_answer": "Option A: <a>",
            "explanation": "The <a> tag with href attribute is used to create hyperlinks"
        },
        "CSS": {
            "question": "Which CSS property is used to change the text color?",
            "options": [
                "Option A: color",
                "Option B: text-color",
                "Option C: font-color",
                "Option D: text-style"
            ],
            "correct_answer": "Option A: color",
            "explanation": "The 'color' property sets the color of text content"
        }
    }
    
    questions = []
    for i, skill in enumerate(skills[:5]):  # Limit to 5 questions
        if skill in skill_questions:
            q_data = skill_questions[skill]
            questions.append({
                "id": f"q{i+1}",
                "skill": skill,
                "question": q_data["question"],
                "options": q_data["options"],
                "correct_answer": q_data["correct_answer"],
                "explanation": q_data["explanation"]
            })
        else:
            # Generic question for unknown skills with proper format
            questions.append({
                "id": f"q{i+1}",
                "skill": skill,
                "question": f"What is {skill} primarily used for in software development?",
                "options": [
                    "Option A: Web development and user interfaces",
                    "Option B: Data analysis and processing", 
                    "Option C: System programming and performance",
                    "Option D: All of the above applications"
                ],
                "correct_answer": "Option D: All of the above applications",
                "explanation": f"{skill} is a versatile technology that can be used across multiple domains in software development"
            })
    
    return {
        "assessment_id": str(uuid.uuid4()),
        "title": "Technical Skills Assessment",
        "difficulty": difficulty,
        "skills_tested": skills,
        "questions": questions
    }

def analyze_assessment_results(assessment_id: str, answers: Dict[str, str], skills: List[str], questions: list = None) -> Dict:
    """Analyze assessment results and identify weak skills using Cohere"""
    if not cohere_client:
        raise Exception("Cohere AI is required for assessment analysis. Please configure a valid API key.")
    
    try:
        # Calculate basic score
        total_questions = len(answers)
        correct_answers = sum(1 for answer in answers.values() if answer == "correct")
        score = (correct_answers / total_questions) * 100 if total_questions > 0 else 0

        # Calculate per-skill scores for skill chart
        skill_question_map = {}
        if questions:
            for q in questions:
                skill = q.get("skill")
                if skill:
                    skill_question_map.setdefault(skill, []).append(q["id"])
        else:
            # Fallback: assume one question per skill, ordered
            skill_question_map = {skill: [f"q{i+1}"] for i, skill in enumerate(skills)}

        skill_scores = []
        for skill, qids in skill_question_map.items():
            skill_total = len(qids)
            skill_correct = sum(1 for qid in qids if answers.get(qid) == "correct")
            skill_score = (skill_correct / skill_total) * 100 if skill_total > 0 else 0
            skill_scores.append({"skill": skill, "score": skill_score})
        
        # Generate analysis prompt
        prompt = f"""
        Analyze the assessment results:
        - Skills tested: {', '.join(skills)}
        - Score: {score}%
        - Total questions: {total_questions}
        - Correct answers: {correct_answers}
        
        Identify weak skills and provide video recommendations. Return JSON format:
        {{
            "assessment_id": "{assessment_id}",
            "score": {score},
            "weak_skills": ["skill1", "skill2"],
            "recommendations": [
                {{
                    "skill": "skill_name",
                    "video_title": "Video Title",
                    "video_url": "https://youtube.com/watch?v=...",
                    "description": "Why this video is recommended"
                }}
            ],
            "improvement_plan": "Personalized improvement suggestions"
        }}
        
        Focus on skills where the user scored poorly or showed gaps. Return ONLY the JSON, no additional text.
        """
        
        response = cohere_client.generate(
            model="command",
            prompt=prompt,
            max_tokens=800,
            temperature=0.5
        )
        
        # Parse the response
        analysis_text = response.generations[0].text.strip()
        
        try:
            # Find JSON in the response
            start_idx = analysis_text.find('{')
            end_idx = analysis_text.rfind('}') + 1
            if start_idx != -1 and end_idx != 0:
                json_str = analysis_text[start_idx:end_idx]
                analysis_data = json.loads(json_str)
                
                # Enhance AI analysis with curated video recommendations
                if "recommendations" not in analysis_data or not analysis_data["recommendations"]:
                    recommendations = []
                    for skill in skills:
                        skill_videos = get_video_recommendations(skill, score)
                        recommendations.extend(skill_videos)
                    analysis_data["recommendations"] = recommendations
            else:
                raise Exception("No JSON found in response")
        except json.JSONDecodeError:
            # If JSON parsing fails, create a structured analysis
            print(f"⚠️ JSON parsing failed for analysis, creating structured response")
            analysis_data = create_structured_analysis(assessment_id, score, skills)
        
        print(f"✅ Analyzed assessment results with Cohere - Score: {score}%")
        # Attach skill_scores to analysis_data
        analysis_data["skill_scores"] = skill_scores
        return analysis_data
        
    except Exception as e:
        print(f"❌ Error analyzing results: {e}")
        # Fallback to structured analysis
        return create_structured_analysis(assessment_id, score, skills)

def create_structured_analysis(assessment_id: str, score: float, skills: List[str]) -> Dict:
    """Create structured analysis with improved video recommendations"""
    # Determine weak skills based on score
    weak_skills = []
    if score < 80:
        weak_skills = skills  # All skills need improvement if score is low
    
    # Generate recommendations using curated video system
    recommendations = []
    for skill in weak_skills:
        skill_videos = get_video_recommendations(skill, score)
        recommendations.extend(skill_videos)
    
    # Create improvement plan based on score
    if score >= 80:
        improvement_plan = "Excellent performance! Keep practicing to maintain your high level of expertise."
    elif score >= 60:
        improvement_plan = f"Good foundation! Focus on practicing {', '.join(weak_skills)} through hands-on projects and the recommended videos."
    else:
        improvement_plan = f"Need improvement in {', '.join(weak_skills)}. Start with the recommended beginner videos and practice regularly."
    
    return {
        "assessment_id": assessment_id,
        "score": score,
        "weak_skills": weak_skills,
        "recommendations": recommendations,
        "improvement_plan": improvement_plan
    }

# In-memory storage for assessments (in production, use a database)
assessments_db = {}

# Create uploads directory if it doesn't exist
UPLOADS_DIR = "uploads"
VIDEOS_DIR = os.path.join(UPLOADS_DIR, "videos")
os.makedirs(VIDEOS_DIR, exist_ok=True)

# Mount static files for video access
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")

@app.get("/")
def root():
    return {"message": "Resume Skill Extractor & Assessment System is running!", "version": "2.0.0"}

@app.post("/analyze_resume")


async def analyze_resume(
    file: UploadFile = File(...),
    name: str = Form(None),
    email: str = Form(None),
    age: int = Form(None),
    gender: str = Form(None),
    location: str = Form(None)
):
    try:
        content = await file.read()
        
        # Extract text based on file type
        if file.filename.lower().endswith('.pdf'):
            text = extract_text_from_pdf(content)
        else:
            text = extract_text_from_txt(content)
        
        if not text.strip():
            return {"error": "Could not extract text from the uploaded file"}

        # Extract skills using local method
        skills = extract_skills_locally(text)
        resume_details = {
            "skills": skills,
            "text_length": len(text),
            "filename": file.filename
        }

        # If user info is provided, store in Firebase
        print(f"[DEBUG] Incoming user info: name={name}, email={email}, age={age}, gender={gender}, location={location}")
        if email and name:
            try:
                user_doc = {
                    "name": name,
                    "email": email,
                    "age": age,
                    "gender": gender,
                    "location": location,
                    "resume_details": resume_details,
                    "resume_filename": file.filename
                }
                print(f"[DEBUG] Writing user_doc to Firestore (no file upload): {user_doc}")
                firestore_db.collection("users").document(email).set(user_doc)
                print(f"[DEBUG] Successfully wrote user_doc for {email} to Firestore.")
            except Exception as firebase_exc:
                print(f"[ERROR] Firestore operation failed: {firebase_exc}")

        return {
            "skills": skills,
            "filename": file.filename,
            "text_length": len(text),
            "skills_count": len(skills),
            "extraction_method": "local_patterns",
            "firebase_stored": bool(email and name)
        }

    except Exception as e:
        print(f"Error processing resume: {e}")
        return {"error": f"Error processing resume: {str(e)}"}

@app.post("/generate_assessment")
async def generate_assessment(request: AssessmentRequest):
    """Generate assessment based on extracted skills"""
    try:
        if not request.skills:
            raise HTTPException(status_code=400, detail="No skills provided")
        
        # Generate assessment using Cohere AI
        assessment = generate_assessment_with_cohere(request.skills, request.difficulty)
        
        # Store assessment in memory
        assessment_id = assessment["assessment_id"]
        assessments_db[assessment_id] = assessment
        
        return {
            "success": True,
            "assessment": assessment,
            "message": f"Assessment generated for {len(request.skills)} skills"
        }
        
    except Exception as e:
        print(f"Error generating assessment: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate_skill_assessment")
async def generate_skill_assessment(request: AssessmentRequest):
    """Generate individual assessment for a single skill"""
    try:
        if not request.skills or len(request.skills) != 1:
            raise HTTPException(status_code=400, detail="Please provide exactly one skill for individual assessment")
        
        skill = request.skills[0]
        
        # Generate assessment using Cohere AI for single skill
        assessment = generate_assessment_with_cohere([skill], request.difficulty)
        
        # Store assessment in memory
        assessment_id = assessment["assessment_id"]
        assessments_db[assessment_id] = assessment
        
        return {
            "success": True,
            "assessment": assessment,
            "message": f"Individual assessment generated for {skill}"
        }
        
    except Exception as e:
        print(f"Error generating skill assessment: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate_all_skill_assessments")
async def generate_all_skill_assessments(request: AssessmentRequest):
    """Generate individual assessments for each skill"""
    try:
        if not request.skills:
            raise HTTPException(status_code=400, detail="No skills provided")
        
        assessments = []
        
        # Generate individual assessment for each skill
        for skill in request.skills:
            try:
                assessment = generate_assessment_with_cohere([skill], request.difficulty)
                assessment_id = assessment["assessment_id"]
                assessments_db[assessment_id] = assessment
                assessments.append({
                    "skill": skill,
                    "assessment_id": assessment_id,
                    "assessment": assessment
                })
            except Exception as e:
                print(f"Error generating assessment for {skill}: {e}")
                assessments.append({
                    "skill": skill,
                    "error": str(e)
                })
        
        return {
            "success": True,
            "assessments": assessments,
            "message": f"Generated {len(assessments)} individual skill assessments"
        }
        
    except Exception as e:
        print(f"Error generating all skill assessments: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/submit_assessment")
async def submit_assessment(submission: AssessmentSubmission):
    """Submit assessment answers and get analysis"""
    try:
        # Get the original assessment
        assessment = assessments_db.get(submission.assessment_id)
        if not assessment:
            raise HTTPException(status_code=404, detail="Assessment not found")
        
        # Check answers against correct answers
        checked_answers = {}
        for question_id, user_answer in submission.answers.items():
            # Find the question in the assessment
            question = next((q for q in assessment["questions"] if q["id"] == question_id), None)
            if question:
                # Check if the answer is correct
                is_correct = user_answer == question["correct_answer"]
                checked_answers[question_id] = "correct" if is_correct else "incorrect"
            else:
                checked_answers[question_id] = "incorrect"
        
        # Analyze results
        analysis = analyze_assessment_results(
            submission.assessment_id,
            checked_answers,
            assessment["skills_tested"],
            assessment.get("questions")
        )
        
        if "error" in analysis:
            raise HTTPException(status_code=500, detail=analysis["error"])
        
        return {
            "success": True,
            "analysis": analysis,
            "message": "Assessment submitted and analyzed successfully"
        }
        
    except Exception as e:
        print(f"Error submitting assessment: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/upload_skill_video")
async def upload_skill_video(
    video: UploadFile = File(...),
    skill: str = None,
    duration: int = None
):
    """Upload a skill demonstration video"""
    try:
        # Validate file type
        if not video.content_type.startswith('video/'):
            raise HTTPException(status_code=400, detail="File must be a video")
        
        # Generate unique filename
        timestamp = int(time.time())
        filename = f"{skill}_{timestamp}_{uuid.uuid4().hex[:8]}.webm"
        file_path = os.path.join(VIDEOS_DIR, filename)
        
        # Save video file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(video.file, buffer)
        
        # Generate video URL
        video_url = f"/uploads/videos/{filename}"
        
        print(f"✅ Video uploaded: {filename} for skill: {skill}")
        
        return {
            "success": True,
            "video_url": video_url,
            "filename": filename,
            "skill": skill,
            "duration": duration,
            "uploaded_at": timestamp
        }
        
    except Exception as e:
        print(f"❌ Error uploading video: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/health")
def health_check():
    return {
        "status": "healthy", 
        "service": "resume-skill-extractor-assessment",
        "cohere_configured": cohere_client is not None
    }

# --- Firebase User Data Endpoints ---

@app.post("/upload_user_data")
async def upload_user_data(
    name: str = None,
    email: str = None,
    age: int = None,
    gender: str = None,
    location: str = None,
    file: UploadFile = File(...)
):
    """Upload user details and resume file to Firebase"""
    try:
        content = await file.read()
        # Save file to Firebase Storage
        ext = os.path.splitext(file.filename)[1]
        blob_name = f"resumes/{email}_{uuid.uuid4().hex}{ext}"
        blob = bucket.blob(blob_name)
        blob.upload_from_string(content, content_type=file.content_type)
        blob.make_public()
        resume_url = blob.public_url

        # Extract text from resume
        if ext.lower() == '.pdf':
            text = extract_text_from_pdf(content)
        else:
            text = extract_text_from_txt(content)

        # Extract details from resume (skills, etc.)
        skills = extract_skills_locally(text)
        resume_details = {
            "skills": skills,
            "text_length": len(text),
            "filename": file.filename
        }

        # Store user data in Firestore
        user_doc = {
            "name": name,
            "email": email,
            "age": age,
            "gender": gender,
            "location": location,
            "resume_url": resume_url,
            "resume_details": resume_details
        }
        firestore_db.collection("users").document(email).set(user_doc)

        return {"success": True, "resume_url": resume_url, "resume_details": resume_details}
    except Exception as e:
        print(f"❌ Error uploading user data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get_user_data/{email}")
def get_user_data(email: str):
    """Retrieve user data from Firebase Firestore by email"""
    try:
        doc = firestore_db.collection("users").document(email).get()
        if doc.exists:
            return doc.to_dict()
        else:
            raise HTTPException(status_code=404, detail="User not found")
    except Exception as e:
        print(f"❌ Error retrieving user data: {e}")
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8002)
