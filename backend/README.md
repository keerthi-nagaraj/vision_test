# Visual Acuity Test - Backend MCP Server

A FastMCP server that provides the complete logic and scoring for the Visual Acuity Test application.

## Overview

This backend server implements all the test logic using FastMCP (Model Context Protocol):
- Question generation (15 questions with 3 size groups)
- Answer processing and validation
- Accuracy calculation and statistics
- Vision category inference (Hyperopia, Myopia, Normal Vision, etc.)
- AI-powered recommendations

## Features

### Test Logic
- **15 Total Questions**: 5 questions each for large (100-120px), medium (60-80px), and small (20-50px) sizes
- **Diverse Content Types**: Letters, numbers, words, shapes, and emoji objects
- **Balanced Generation**: Random question selection within each size group

### Scoring System
- **Overall Accuracy**: Percentage of correct answers
- **Size Group Analysis**: Separate accuracy for each size category
- **Response Time Tracking**: Average response time per answer

### Vision Analysis
- **Hyperopia Detection**: Issues with large targets (farsightedness)
- **Myopia Detection**: Issues with small targets (nearsightedness)
- **General Vision Weakness**: Consistent performance issues
- **Normal Vision**: Excellent performance across all sizes

### AI Recommendations
- Personalized recommendations based on test performance
- Fallback recommendations if AI service unavailable
- Thresholds for specific recommendations

## Installation

### Prerequisites
- Python 3.8+
- Virtual environment (recommended)

### Setup

```bash
cd ~/keerthi/Vision_test

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install mcp fastmcp

# Or install from requirements file
pip install -r backend/requirements-mcp.txt
```

## Running the Server

### Option 1: Direct Python (streamable HTTP on port 8000)
```bash
source .venv/bin/activate
python backend/server.py
```

### Option 2: Python module
```bash
source .venv/bin/activate
python -m backend
```

The server exposes MCP tools at `http://localhost:8000/mcp` using **streamable HTTP** transport.

### Frontend
```bash
cd frontend
npm install
npm run dev
```

The Vite dev server proxies `/mcp` to the backend. Open `/visualacuity` to run the test.

## Available Tools

### 1. `initialize_test_session`
Initialize a new test session.

**Parameters:**
- `session_id` (optional): Unique session identifier. Auto-generated if not provided.

**Returns:**
```json
{
  "session_id": "session_1234567890_5678",
  "total_questions": 15,
  "questions_generated": true
}
```

### 2. `get_question`
Retrieve the next question for the session.

**Parameters:**
- `session_id`: The session identifier

**Returns:**
```json
{
  "question_number": 1,
  "display": "E",
  "size": 115,
  "size_group": "large",
  "category": "letter"
}
```

### 3. `submit_answer`
Submit an answer to the current question.

**Parameters:**
- `session_id`: The session identifier
- `user_answer`: The user's answer
- `response_time_ms`: Time taken to answer (in milliseconds)
- `timeout` (optional): Whether the answer timed out (default: false)

**Returns:**
```json
{
  "correct": true,
  "expected_answer": "e",
  "your_answer": "E",
  "questions_answered": 1,
  "questions_remaining": 14
}
```

### 4. `complete_test`
Finish the test and get full results.

**Parameters:**
- `session_id`: The session identifier

**Returns:**
```json
{
  "session_id": "session_1234567890_5678",
  "total_questions": 15,
  "correct_answers": 12,
  "incorrect_answers": 3,
  "overall_accuracy": 80,
  "large": {
    "total": 5,
    "correct": 5,
    "incorrect": 0,
    "accuracy": 100
  },
  "medium": {
    "total": 5,
    "correct": 4,
    "incorrect": 1,
    "accuracy": 80
  },
  "small": {
    "total": 5,
    "correct": 3,
    "incorrect": 2,
    "accuracy": 60
  },
  "average_response_time": 2500,
  "vision_category": "Possible Myopia (Nearsightedness)",
  "recommendations": [
    "Difficulty with small-size recognition detected..."
  ],
  "timestamp": "2026-07-02T21:00:00"
}
```

### 5. `get_results`
Retrieve previous test results.

**Parameters:**
- `session_id`: The session identifier

**Returns:** Same as `complete_test`

### 6. `get_vision_analysis`
Get detailed vision analysis for a session.

**Parameters:**
- `session_id`: The session identifier

**Returns:**
```json
{
  "session_id": "session_1234567890_5678",
  "vision_category": "Possible Myopia (Nearsightedness)",
  "recommendations": [
    "Difficulty with small-size recognition detected...",
    "...more recommendations..."
  ],
  "overall_accuracy": 80
}
```

## Configuration

### Test Parameters (in `server.py`)

```python
QUESTIONS_PER_SIZE_GROUP = 5  # Questions per size group
QUESTION_TIMER_DURATION = 5000  # 5 seconds per question
ACCURACY_THRESHOLD_LOW = 70  # Threshold for vision issues
ACCURACY_THRESHOLD_OVERALL = 85  # Overall accuracy threshold
```

### Size Ranges

```python
SIZE_RANGES = {
    'large': {'min': 100, 'max': 120},
    'medium': {'min': 60, 'max': 80},
    'small': {'min': 20, 'max': 50}
}
```

## Architecture

### Data Flow

1. **Session Initialization** → Generate 15 questions
2. **Question Retrieval** → Get next question from queue
3. **Answer Processing** → Validate and score answer
4. **Statistics Update** → Update size group stats
5. **Test Completion** → Calculate vision category and recommendations

### Session Management

Sessions are stored in memory during server runtime:
```python
test_sessions: Dict[str, dict]
```

Each session contains:
- Questions list
- Current question index
- Scoring statistics
- Response times
- Size group performance

## Example Workflow

```python
# 1. Initialize session
session = initialize_test_session()
session_id = session['session_id']

# 2. Get first question
q1 = get_question(session_id)
# Returns: question_number=1, display="E", size=115, size_group="large"

# 3. Submit answer
result = submit_answer(session_id, "e", 2000)
# Returns: correct=true, questions_remaining=14

# 4. Get next question and repeat...
q2 = get_question(session_id)
submit_answer(session_id, "5", 2100)
# ... 13 more questions

# 5. Complete test
final_result = complete_test(session_id)
# Returns full results with vision analysis
```

## Integration with Frontend

The frontend (SvelteKit) communicates with this server through HTTP API calls or direct tool calls via MCP.

### Frontend to Backend Flow

1. Frontend initializes test → calls `initialize_test_session`
2. Frontend displays question → calls `get_question`
3. User answers → Frontend calls `submit_answer`
4. Test completes → Frontend calls `complete_test`
5. Display results → Uses data from `complete_test`

## Troubleshooting

### "Module not found" errors
```bash
# Ensure virtual environment is activated
source .venv/bin/activate

# Reinstall dependencies
pip install -r backend/requirements-mcp.txt
```

### Server won't start
```bash
# Check Python version
python --version  # Should be 3.8+

# Verify imports
python -c "import mcp; import fastmcp"
```

### Test results not making sense
- Check response times are in milliseconds
- Verify session_id is correct
- Ensure `timeout=false` for normal answers

## Future Enhancements

- [ ] Database persistence for test history
- [ ] User authentication and profiles
- [ ] Machine learning for better recommendations
- [ ] WebSocket support for real-time updates
- [ ] Face detection integration
- [ ] Eye-tracking calibration
- [ ] Multi-language support

## License

MIT License

## Support

For issues or questions, contact the development team.
