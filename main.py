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

app = FastAPI(title="SumaiAgent API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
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
        "address": ""
    }

    lines = text.split('\n')

    for line in lines:
        line = line.strip()

        # Look for title line with location info (first priority)
        if '—' in line and ('区' in line or '市' in line):
            # Extract location from title
            parts = line.split('—')
            if len(parts) > 1:
                location_part = parts[1].strip()
                # Remove type info like ｜区分マンション（OC）
                if '｜' in location_part:
                    location_part = location_part.split('｜')[0].strip()
                if location_part:
                    property_info["property_name"] = location_part
                    break  # Use first match and stop looking

    # If no title found, look for address (所在)
    if not property_info["property_name"]:
        for line in lines:
            line = line.strip()
            if line.startswith('所在'):
                # Extract address after 所在
                address_match = re.search(r'所在\s+(.+)', line)
                if address_match:
                    address = address_match.group(1).strip()
                    property_info["address"] = address
                    # Extract city/ward from address for property name
                    city_match = re.search(r'(.*?[都道府県].*?[区市町村])', address)
                    if city_match:
                        property_info["property_name"] = city_match.group(1)
                    else:
                        property_info["property_name"] = address
                    break

    # If still no property name, look for building name (棟名・号室)
    if not property_info["property_name"]:
        for line in lines:
            line = line.strip()
            if line.startswith('棟名・号室'):
                building_match = re.search(r'棟名・号室[／/]\S*\s+(.+)', line)
                if building_match:
                    building_name = building_match.group(1).strip()
                    if building_name and building_name != "—":
                        property_info["property_name"] = building_name
                        break

    # Clean up property name
    if property_info["property_name"]:
        # Remove extra whitespace and common suffixes
        property_info["property_name"] = re.sub(r'\s+', ' ', property_info["property_name"]).strip()

    # Fallback: use generic name if no property info found
    if not property_info["property_name"]:
        property_info["property_name"] = "物件情報"

    return property_info

def read_docx_content(file_content: bytes) -> str:
    """Read content from Word document"""
    try:
        doc = Document(io.BytesIO(file_content))
        full_text = []
        for paragraph in doc.paragraphs:
            full_text.append(paragraph.text)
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
        # Check if a specific property is selected for RAG search
        if message.selected_property_id:
            selected_property = next(
                (p for p in properties_storage if p["id"] == message.selected_property_id),
                None
            )

            if selected_property:
                # Perform RAG-like search on the selected property
                search_results = search_property_content(message.content, selected_property["content"])

                if search_results:
                    response = f"【{selected_property['property_name']}】について:\n\n{search_results}\n\n詳しい情報が必要でしたら、具体的にお聞きください。"
                else:
                    response = f"【{selected_property['property_name']}】について、「{message.content}」に関する情報が見つかりませんでした。別の質問をお試しください。"
            else:
                response = "選択された物件が見つかりません。"
        else:
            # General response when no specific property is selected
            response = f"登録されている{property_count}件の物件があります。特定の物件について詳しく知りたい場合は、物件を選択してください。質問内容: {message.content}"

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

    # Save to persistent storage
    save_properties(properties_storage)

    return {
        "filename": file.filename,
        "property_name": property_name,
        "message": f"物件 '{property_name}' がアップロードされました",
        "property_id": property_data["id"]
    }

@app.delete("/api/properties/{property_id}")
async def delete_property(property_id: int):
    global properties_storage
    properties_storage = [p for p in properties_storage if p["id"] != property_id]
    # Save to persistent storage
    save_properties(properties_storage)
    return {"message": "物件が削除されました"}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)