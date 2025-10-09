import os
import re
import numpy as np
from typing import List, Dict, Optional
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from openai import OpenAI
import json
from datetime import datetime


class RAGAgent:
    def __init__(self, openai_api_key: Optional[str] = None):
        """Initialize RAG Agent with OpenAI API key"""
        self.openai_client = None
        if openai_api_key:
            self.openai_client = OpenAI(api_key=openai_api_key)

        self.vectorizer = TfidfVectorizer(
            max_features=2000,
            ngram_range=(1, 3),  # Include trigrams for better Japanese matching
            stop_words=None,
            token_pattern=r'[^\s]+',  # Match any non-whitespace sequence
            analyzer='char_wb',  # Character n-grams work better for Japanese
            min_df=1,  # Include all terms
            sublinear_tf=True  # Use sublinear scaling
        )
        self.document_chunks = []
        self.document_vectors = None
        self.property_metadata = {}

    def chunk_document(self, text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
        """Split document into chunks with overlap"""
        chunks = []
        lines = text.split('\n')
        current_chunk = []
        current_length = 0

        for line in lines:
            line_length = len(line)

            if current_length + line_length > chunk_size and current_chunk:
                chunks.append('\n'.join(current_chunk))

                # Keep some lines for overlap
                overlap_lines = current_chunk[-max(1, len(current_chunk) // 4):]
                current_chunk = overlap_lines + [line] if overlap_lines else [line]
                current_length = sum(len(l) for l in current_chunk)
            else:
                current_chunk.append(line)
                current_length += line_length

        if current_chunk:
            chunks.append('\n'.join(current_chunk))

        return [chunk for chunk in chunks if chunk.strip()]

    def add_property_document(self, property_id: int, property_name: str, content: str):
        """Add a property document to the RAG system"""
        # Clean and preprocess content
        cleaned_content = self.preprocess_text(content)

        # Split into chunks
        chunks = self.chunk_document(cleaned_content)

        # Store chunks with metadata
        for i, chunk in enumerate(chunks):
            chunk_data = {
                'property_id': property_id,
                'property_name': property_name,
                'chunk_index': i,
                'content': chunk,
                'timestamp': datetime.now().isoformat()
            }
            self.document_chunks.append(chunk_data)

        # Store property metadata
        self.property_metadata[property_id] = {
            'property_name': property_name,
            'chunk_count': len(chunks),
            'total_length': len(content)
        }

        # Rebuild vectors
        self._rebuild_vectors()

    def preprocess_text(self, text: str) -> str:
        """Clean and preprocess text"""
        # Remove extra whitespace
        text = re.sub(r'\s+', ' ', text)

        # Keep Japanese characters, numbers, and basic punctuation
        text = re.sub(r'[^\w\s\u3040-\u309F\u30A0-\u30FF\u4E00-\u9FAF\uFF00-\uFFEF\d\.,\-\(\)／円万]', ' ', text)

        return text.strip()

    def _rebuild_vectors(self):
        """Rebuild TF-IDF vectors for all chunks"""
        if not self.document_chunks:
            return

        chunk_texts = [chunk['content'] for chunk in self.document_chunks]
        self.document_vectors = self.vectorizer.fit_transform(chunk_texts)

    def search_relevant_chunks(self, query: str, property_id: Optional[int] = None, top_k: int = 5) -> List[Dict]:
        """Search for relevant document chunks"""
        if not self.document_chunks or self.document_vectors is None:
            return []

        # Filter chunks by property if specified
        candidate_indices = []
        for i, chunk in enumerate(self.document_chunks):
            if property_id is None or chunk['property_id'] == property_id:
                candidate_indices.append(i)

        if not candidate_indices:
            return []

        # Vectorize query
        query_processed = self.preprocess_text(query)
        query_vector = self.vectorizer.transform([query_processed])

        # Calculate similarities
        candidate_vectors = self.document_vectors[candidate_indices]
        similarities = cosine_similarity(query_vector, candidate_vectors)[0]

        # Get top-k results
        top_indices = np.argsort(similarities)[::-1][:top_k]

        results = []
        for idx in top_indices:
            actual_idx = candidate_indices[idx]
            chunk = self.document_chunks[actual_idx]
            results.append({
                **chunk,
                'similarity_score': float(similarities[idx])
            })

        return results

    def extract_structured_data(self, content: str) -> Dict:
        """Extract structured data from content for quick reference"""
        data = {}

        # 賃料 (複数パターン対応)
        rent_patterns = [
            r'賃料[／/・\s]*¥?([\d,]+)',
            r'賃料・共益\s+賃料¥?([\d,]+)'
        ]
        for pattern in rent_patterns:
            match = re.search(pattern, content)
            if match:
                data['rent'] = int(match.group(1).replace(',', ''))
                break

        # 価格 (複数パターン対応)
        price_patterns = [
            r'希望売却価格[（(]最低[）)]\s*¥?([\d,]+)',
            r'ご?希望売却価格\s+¥?([\d,]+)',
            r'希望売却価格\s+¥?([\d,]+)（最低\s*¥?([\d,]+)）',
            r'売却価格\s+¥?([\d,]+)'
        ]
        for pattern in price_patterns:
            match = re.search(pattern, content)
            if match:
                data['price'] = int(match.group(1).replace(',', ''))
                if len(match.groups()) >= 2 and match.group(2):
                    data['min_price'] = int(match.group(2).replace(',', ''))
                break

        # 築年月 (複数パターン対応)
        built_patterns = [
            r'築年月\s*(\d{4})[／/](\d{1,2})',
            r'築年数\s*(\d{4})年(\d{1,2})月',
            r'(\d{4})[／/](\d{1,2})\（築(\d+)年\）'
        ]
        for pattern in built_patterns:
            match = re.search(pattern, content)
            if match:
                data['built_year'] = int(match.group(1))
                data['built_month'] = int(match.group(2))
                data['age'] = 2025 - int(match.group(1))
                break

        # 面積 (複数パターン対応)
        area_patterns = [
            r'専有\s*([\d.]+)㎡',
            r'延床／専有\s+専有\s*([\d.]+)㎡',
            r'建物面積\s+専有\s*([\d.]+)㎡'
        ]
        for pattern in area_patterns:
            match = re.search(pattern, content)
            if match:
                data['area'] = float(match.group(1))
                break

        # 間取り (複数パターン対応)
        layout_patterns = [
            r'間取り・方位\s*([^\n\t]+)',
            r'間取り\s+([^\n\t]+)',
            r'(\d+[SLDK]+)[・･]?([^\n\t]*)'
        ]
        for pattern in layout_patterns:
            match = re.search(pattern, content)
            if match:
                data['layout'] = match.group(1).strip()
                break

        # 所在・住所 (複数パターン対応)
        location_patterns = [
            r'所在\s+([^\n\t]+)',
            r'物件所在地\s+([^\n\t]+)',
            r'神奈川県[^\n\t]+|東京都[^\n\t]+|大阪府[^\n\t]+'
        ]
        for pattern in location_patterns:
            match = re.search(pattern, content)
            if match:
                data['location'] = match.group(1).strip() if match.lastindex else match.group(0).strip()
                break

        # 管理費
        mgmt_patterns = [
            r'管理¥?([\d,]+)[／/]月',
            r'管理費[／・\s]+¥?([\d,]+)'
        ]
        for pattern in mgmt_patterns:
            match = re.search(pattern, content)
            if match:
                data['management_fee'] = int(match.group(1).replace(',', ''))
                break

        # 修繕積立金
        repair_patterns = [
            r'修繕¥?([\d,]+)[／/]月',
            r'修繕積立金[／・\s]+¥?([\d,]+)'
        ]
        for pattern in repair_patterns:
            match = re.search(pattern, content)
            if match:
                data['repair_reserve'] = int(match.group(1).replace(',', ''))
                break

        # 固定資産税
        tax_patterns = [
            r'固定資産税\s+年税額\s+約¥?([\d,]+)',
            r'固定資産税等\s+年税額\s+約¥?([\d,]+)'
        ]
        for pattern in tax_patterns:
            match = re.search(pattern, content)
            if match:
                data['property_tax'] = int(match.group(1).replace(',', ''))
                break

        return data

    def enhance_query_with_llm(self, user_query: str) -> Dict[str, any]:
        """Use LLM to understand user intent and extract search keywords"""
        if not self.openai_client:
            return {'keywords': [user_query], 'intent': 'general'}

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": """あなたは不動産物件検索のクエリ分析エージェントです。
ユーザーの質問を分析し、以下のJSON形式で返してください：
{
  "intent": "質問の意図（price/rent/age/area/layout/location/equipment/general）",
  "keywords": ["検索キーワード1", "キーワード2"],
  "need_calculation": true/false,
  "response_type": "simple/detailed"
}"""},
                    {"role": "user", "content": f"質問: {user_query}"}
                ],
                response_format={"type": "json_object"},
                max_tokens=200,
                temperature=0
            )
            return json.loads(response.choices[0].message.content)
        except Exception as e:
            print(f"Query enhancement error: {e}")
            return {'keywords': [user_query], 'intent': 'general', 'response_type': 'detailed'}

    def generate_llm_response(self, query: str, context_chunks: List[Dict], property_name: str = "", query_analysis: Dict = None) -> str:
        """Generate response using LLM with RAG context"""
        if not self.openai_client:
            return self._generate_simple_response(query, context_chunks, property_name)

        # Extract structured data for quick facts
        combined_content = "\n".join([chunk['content'] for chunk in context_chunks])
        structured_data = self.extract_structured_data(combined_content)

        # Prepare context with structured data
        context_parts = []

        # Add structured data summary
        if structured_data:
            facts = []
            if 'rent' in structured_data:
                facts.append(f"賃料: ¥{structured_data['rent']:,}/月")
            if 'price' in structured_data:
                price_str = f"売却価格: ¥{structured_data['price']:,}"
                if 'min_price' in structured_data:
                    price_str += f"（最低: ¥{structured_data['min_price']:,}）"
                facts.append(price_str)
            if 'age' in structured_data:
                facts.append(f"築{structured_data['age']}年（{structured_data['built_year']}年{structured_data['built_month']}月築）")
            if 'area' in structured_data:
                facts.append(f"専有面積: {structured_data['area']}㎡")
            if 'layout' in structured_data:
                facts.append(f"間取り: {structured_data['layout']}")
            if 'location' in structured_data:
                facts.append(f"所在: {structured_data['location']}")
            if 'management_fee' in structured_data:
                facts.append(f"管理費: ¥{structured_data['management_fee']:,}/月")
            if 'repair_reserve' in structured_data:
                facts.append(f"修繕積立金: ¥{structured_data['repair_reserve']:,}/月")
            if 'property_tax' in structured_data:
                facts.append(f"固定資産税: 約¥{structured_data['property_tax']:,}/年")

            if facts:
                context_parts.append("【物件基本情報】\n" + "\n".join(facts))

        # Add detailed context
        context_parts.append("\n【詳細情報】")
        for i, chunk in enumerate(context_chunks[:3]):
            context_parts.append(f"\n{chunk['content'][:500]}")

        context_text = "\n".join(context_parts)

        # Determine response style based on query analysis
        intent = query_analysis.get('intent', 'general') if query_analysis else 'general'
        response_type = query_analysis.get('response_type', 'detailed') if query_analysis else 'detailed'

        if response_type == 'simple' or intent in ['price', 'rent', 'age', 'area']:
            instruction = "質問に対して簡潔かつ正確に回答してください。数字は必ず含めてください。"
            max_tokens = 300
        else:
            instruction = "質問に対して、関連する情報を含めて詳しく回答してください。"
            max_tokens = 600

        # Create prompt
        system_prompt = f"""あなたは不動産の専門アシスタントです。提供された物件情報を基に、ユーザーの質問に答えてください。

{instruction}

回答のガイドライン:
1. 正確な数字や事実を最優先で提示してください
2. ユーザーの質問に直接答えてから、補足情報を追加してください
3. 情報がない場合は正直にその旨を伝えてください
4. 自然で会話的な日本語で回答してください"""

        user_prompt = f"""物件: {property_name}

{context_text}

質問: {query}"""

        try:
            response = self.openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=max_tokens,
                temperature=0.3
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"OpenAI API Error: {e}")
            return self._generate_simple_response(query, context_chunks, property_name)

    def _generate_simple_response(self, query: str, context_chunks: List[Dict], property_name: str = "") -> str:
        """Generate simple response without LLM (fallback)"""
        if not context_chunks:
            return f"【{property_name}】について、「{query}」に関する情報が見つかりませんでした。"

        # Simple keyword-based response
        response_parts = [f"【{property_name}】について、以下の情報が見つかりました：\n"]

        for i, chunk in enumerate(context_chunks[:3]):  # Limit to top 3
            # Extract relevant lines that contain query keywords
            query_keywords = query.lower().split()
            chunk_lines = chunk['content'].split('\n')
            relevant_lines = []

            for line in chunk_lines:
                if any(keyword in line.lower() for keyword in query_keywords):
                    relevant_lines.append(line.strip())

            if relevant_lines:
                response_parts.append(f"\n{i+1}. {chr(10).join(relevant_lines[:2])}")

        if len(response_parts) == 1:  # No relevant content found
            response_parts.append(f"\n関連する情報:\n{context_chunks[0]['content'][:200]}...")

        return "".join(response_parts)

    def query(self, question: str, property_id: Optional[int] = None) -> str:
        """Main query method for RAG system with intelligent query understanding"""
        print(f"\n[RAG Query] Question: {question}, Property ID: {property_id}")

        # Require property selection
        if property_id is None:
            return "物件が選択されていません。管理者画面で物件を選択してから質問してください。"

        # Verify property exists
        if property_id not in self.property_metadata:
            return f"物件ID {property_id} が見つかりません。"

        property_name = self.property_metadata[property_id]['property_name']

        # Step 1: Analyze query with LLM
        query_analysis = self.enhance_query_with_llm(question)
        print(f"[Query Analysis] {query_analysis}")

        # Step 2: Use enhanced keywords for search
        search_query = question
        if query_analysis and 'keywords' in query_analysis:
            # Combine original query with extracted keywords
            search_query = question + " " + " ".join(query_analysis['keywords'])

        print(f"[Search Query] {search_query}")

        # Step 3: Search for relevant chunks (only for selected property)
        relevant_chunks = self.search_relevant_chunks(
            search_query,
            property_id=property_id,
            top_k=5
        )

        if not relevant_chunks:
            return f"【{property_name}】について、「{question}」に関する情報が見つかりませんでした。別の質問をお試しください。"

        print(f"[Found] {len(relevant_chunks)} relevant chunks from property: {property_name}")

        # Step 4: Generate response using LLM with query analysis
        return self.generate_llm_response(question, relevant_chunks, property_name, query_analysis)

    def remove_property_document(self, property_id: int):
        """Remove a property document from the RAG system"""
        # Remove chunks for this property
        self.document_chunks = [
            chunk for chunk in self.document_chunks
            if chunk['property_id'] != property_id
        ]

        # Remove property metadata
        if property_id in self.property_metadata:
            del self.property_metadata[property_id]

        # Rebuild vectors
        self._rebuild_vectors()

        print(f"Removed property {property_id} from RAG system. Remaining chunks: {len(self.document_chunks)}")

    def get_properties_summary(self) -> Dict:
        """Get summary of all loaded properties"""
        return {
            'total_properties': len(self.property_metadata),
            'total_chunks': len(self.document_chunks),
            'properties': self.property_metadata
        }


# Global RAG agent instance
rag_agent = RAGAgent()