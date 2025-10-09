from fastapi import FastAPI, File, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import uvicorn
import os
import json
from datetime import datetime
import re
from docx import Document
import io
from rag_agent import rag_agent

app = FastAPI(title="SumaiAgent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Persistent storage file
PROPERTIES_FILE = "properties_data.json"

# Load properties from file on startup
def load_properties():
    if os.path.exists(PROPERTIES_FILE):
        try:
            with open(PROPERTIES_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading properties: {e}")
    return []

# Save properties to file
def save_properties(properties):
    try:
        with open(PROPERTIES_FILE, 'w', encoding='utf-8') as f:
            json.dump(properties, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Error saving properties: {e}")

# Initialize properties storage
properties_storage = load_properties()

# Initialize RAG agent with OpenAI API key (if available)
from dotenv import load_dotenv
load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
if OPENAI_API_KEY:
    try:
        from openai import OpenAI
        rag_agent.openai_client = OpenAI(api_key=OPENAI_API_KEY)
        print("OpenAI client initialized successfully")
    except Exception as e:
        print(f"OpenAI client initialization failed: {e}")
        rag_agent.openai_client = None

# Load existing properties into RAG system
def init_rag_with_existing_properties():
    for prop in properties_storage:
        rag_agent.add_property_document(
            property_id=prop["id"],
            property_name=prop["property_name"],
            content=prop["content"]
        )

# Initialize RAG with existing properties on startup
init_rag_with_existing_properties()

class Message(BaseModel):
    content: str
    selected_property_id: Optional[int] = None

class Property(BaseModel):
    id: int
    filename: str
    property_name: str
    content: str
    uploaded_at: str

def extract_property_info_from_text(text: str) -> dict:
    """Extract property name and address from text content"""
    property_info = {
        "property_name": "",
        "address": "",
        "property_type": ""
    }

    lines = text.split('\n')
    full_text = ' '.join(lines)

    # Extract property type
    type_match = re.search(r'物件種別\s+[^\n]*?☑([^\s□]+)', full_text)
    if type_match:
        property_info["property_type"] = type_match.group(1).strip()

    # Priority 1: Look for title line with location info
    for line in lines:
        line = line.strip()
        if '—' in line and ('区' in line or '市' in line):
            parts = line.split('—')
            if len(parts) > 1:
                location_part = parts[1].strip()
                if '｜' in location_part:
                    location_part = location_part.split('｜')[0].strip()
                if location_part:
                    property_info["property_name"] = location_part
                    break

    # Priority 2: Look for "物件所在地" in table format
    if not property_info["property_name"]:
        address_match = re.search(r'物件所在地\s+([^\n]+)', full_text)
        if address_match:
            address = address_match.group(1).strip()
            property_info["address"] = address
            # Extract city/ward from address
            city_match = re.search(r'(.*?[都道府県].*?[区市町村])', address)
            if city_match:
                base_name = city_match.group(1)
                # Add property type if available
                if property_info["property_type"]:
                    property_info["property_name"] = f"{base_name}・{property_info['property_type']}"
                else:
                    property_info["property_name"] = base_name
            else:
                property_info["property_name"] = address

    # Priority 3: Look for old format "所在"
    if not property_info["property_name"]:
        for line in lines:
            line = line.strip()
            if line.startswith('所在'):
                address_match = re.search(r'所在\s+(.+)', line)
                if address_match:
                    address = address_match.group(1).strip()
                    property_info["address"] = address
                    city_match = re.search(r'(.*?[都道府県].*?[区市町村])', address)
                    if city_match:
                        base_name = city_match.group(1)
                        if property_info["property_type"]:
                            property_info["property_name"] = f"{base_name}・{property_info['property_type']}"
                        else:
                            property_info["property_name"] = base_name
                    else:
                        property_info["property_name"] = address
                    break

    # Clean up property name
    if property_info["property_name"]:
        property_info["property_name"] = re.sub(r'\s+', ' ', property_info["property_name"]).strip()

    # Fallback
    if not property_info["property_name"]:
        property_info["property_name"] = "物件情報"

    return property_info

def read_docx_content(file_content: bytes) -> str:
    """Read content from Word document including tables"""
    try:
        doc = Document(io.BytesIO(file_content))
        full_text = []

        # Read paragraphs and tables in document order
        for element in doc.element.body:
            if element.tag.endswith('p'):  # Paragraph
                para = None
                for p in doc.paragraphs:
                    if p._element == element:
                        para = p
                        break
                if para and para.text.strip():
                    full_text.append(para.text)

            elif element.tag.endswith('tbl'):  # Table
                table = None
                for t in doc.tables:
                    if t._element == element:
                        table = t
                        break
                if table:
                    for row in table.rows:
                        row_text = '\t'.join(cell.text.strip() for cell in row.cells)
                        if row_text.strip():
                            full_text.append(row_text)

        return '\n'.join(full_text)
    except Exception as e:
        return f"Word文書の読み込みエラー: {str(e)}"

@app.get("/")
async def root():
    return {"message": "SumaiAgent API is running"}

@app.get("/api/properties")
async def get_properties():
    return {"properties": properties_storage, "count": len(properties_storage)}

def search_property_content(query: str, property_content: str) -> str:
    """Simple RAG-like search in property content"""
    lines = property_content.split('\n')
    relevant_lines = []

    query_keywords = query.lower().split()

    for line in lines:
        line_lower = line.lower()
        # Check if any query keyword appears in the line
        if any(keyword in line_lower for keyword in query_keywords):
            relevant_lines.append(line.strip())

    if relevant_lines:
        return '\n'.join(relevant_lines[:5])  # Return top 5 matches
    return ""

@app.post("/api/message")
async def send_message(message: Message):
    property_count = len(properties_storage)

    if property_count == 0:
        response = "現在、物件情報が登録されていません。管理者にお問い合わせください。"
    else:
        try:
            # Use RAG agent for intelligent responses
            print(f"Processing query: '{message.content}' for property_id: {message.selected_property_id}")
            print(f"RAG agent has {len(rag_agent.document_chunks)} chunks loaded")

            response = rag_agent.query(
                question=message.content,
                property_id=message.selected_property_id
            )
            print(f"RAG response: {response[:100]}...")
        except Exception as e:
            print(f"RAG query error: {e}")
            import traceback
            traceback.print_exc()
            # Fallback to simple response
            if message.selected_property_id:
                selected_property = next(
                    (p for p in properties_storage if p["id"] == message.selected_property_id),
                    None
                )
                if selected_property:
                    search_results = search_property_content(message.content, selected_property["content"])
                    if search_results:
                        response = f"【{selected_property['property_name']}】について:\n\n{search_results}"
                    else:
                        response = f"【{selected_property['property_name']}】について、「{message.content}」に関する情報が見つかりませんでした。"
                else:
                    response = "選択された物件が見つかりません。"
            else:
                response = f"登録されている{property_count}件の物件があります。特定の物件について詳しく知りたい場合は、物件を選択してください。"

    return {"response": response}

@app.post("/api/upload")
async def upload_file(file: UploadFile = File(...)):
    # Read file content
    content = await file.read()

    file_content = ""
    property_name = "物件情報"

    try:
        # Check if it's a Word document
        if file.filename and file.filename.lower().endswith(('.docx', '.doc')):
            # Read Word document
            file_content = read_docx_content(content)
        else:
            # Try to decode as text
            file_content = content.decode('utf-8')

        # Extract property information
        property_info = extract_property_info_from_text(file_content)
        property_name = property_info["property_name"]

    except UnicodeDecodeError:
        file_content = f"Binary file: {file.filename}"
        property_name = file.filename

    # Create property record
    property_data = {
        "id": len(properties_storage) + 1,
        "filename": file.filename,
        "property_name": property_name,
        "content": file_content,
        "uploaded_at": datetime.now().isoformat()
    }

    properties_storage.append(property_data)

    # Add to RAG system
    try:
        print(f"Adding to RAG system: property_id={property_data['id']}, name='{property_name}', content_length={len(file_content)}")
        rag_agent.add_property_document(
            property_id=property_data["id"],
            property_name=property_name,
            content=file_content
        )
        print(f"Successfully added to RAG. Total chunks: {len(rag_agent.document_chunks)}")

        # Test query right after upload
        test_response = rag_agent.query("賃料", property_id=property_data["id"])
        print(f"Test query response: {test_response[:100]}...")
    except Exception as e:
        print(f"Error adding to RAG system: {e}")
        import traceback
        traceback.print_exc()

    # Save to persistent storage
    save_properties(properties_storage)

    return {
        "filename": file.filename,
        "property_name": property_name,
        "message": f"物件 '{property_name}' がアップロードされ、AIエージェントに登録されました",
        "property_id": property_data["id"]
    }

@app.delete("/api/properties/{property_id}")
async def delete_property(property_id: int):
    global properties_storage

    # Find property before deletion for logging
    property_to_delete = next((p for p in properties_storage if p["id"] == property_id), None)
    if not property_to_delete:
        return {"error": "物件が見つかりません"}, 404

    print(f"Deleting property: {property_id} - {property_to_delete.get('property_name', 'Unknown')}")

    # Remove from properties storage
    properties_storage = [p for p in properties_storage if p["id"] != property_id]

    # Remove from RAG system
    try:
        rag_agent.remove_property_document(property_id)
        print(f"Successfully removed property {property_id} from RAG system")
    except Exception as e:
        print(f"Error removing property {property_id} from RAG system: {e}")

    # Save to persistent storage
    save_properties(properties_storage)

    return {"message": f"物件「{property_to_delete.get('property_name', 'Unknown')}」が削除されました"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8100)