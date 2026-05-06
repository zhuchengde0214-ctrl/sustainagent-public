# data_storage

Runtime and admin data for SustainAgent. Three fully independent stores — never mixed.

```
data_storage/
├── kb_data/                    # Knowledge base (admin-managed, S3-backed)
├── file_retrieve/              # File retrieval library (admin-managed, local)
└── memory_data/                # Session memory (runtime, written by the app)
```

---

## kb_data/

**What:** Sustainability knowledge base — methodology docs, material specs, regulations.  
**Who writes:** Admins only, via `create_db.py`.  
**Who reads:** MCP tool `answer_from_knowledge_base`.  
**Storage:** S3 (source of truth) + local cache at `kb_data/chroma/`.

```
kb_data/
├── create_db.py        # Admin script — init / add / delete
├── upload_files/       # Drop PDFs here, then run: python create_db.py add
└── chroma/             # Local ChromaDB cache (collection: kb_documents)
```

**Pipeline per PDF:**  `upload_files/*.pdf` → Data_pipeline (PDF → Markdown) → chunking strategy → Cohere embed → ChromaDB upsert → S3 push

**Usage:**
```bash
# Drop PDFs into upload_files/, then:
python data_storage/kb_data/create_db.py add          # ingest all PDFs in upload_files/
python data_storage/kb_data/create_db.py add -u       # re-ingest (overwrite existing)
python data_storage/kb_data/create_db.py delete report.pdf
python data_storage/kb_data/create_db.py init         # wipe and recreate (syncs to S3)
```

**Environment variables required:**
```
CHROMA_S3_BUCKET   S3 bucket name
CHROMA_S3_PREFIX   Key prefix (default: "chroma")
BEDROCK_REGION     AWS region (default: us-east-1)
```

---

## file_retrieve/

**What:** Admin-curated file retrieval library — SDS sheets, PCF reports, product data sheets.  
**Who writes:** Admins only, via `create_db.py`.  
**Who reads:** MCP tool `retrieve_document`.  
**Storage:** Local only at `file_retrieve/chroma/` (not synced to S3).

```
file_retrieve/
├── create_db.py        # Admin script — init / add / delete
├── upload_files/       # Drop PDFs here, then run: python create_db.py add
└── chroma/             # Local ChromaDB (collection: file_documents)
```

**Pipeline per PDF:**  `upload_files/*.pdf` → Data_pipeline (PDF → Markdown) → chunking strategy → Cohere embed → ChromaDB upsert

**Usage:**
```bash
# Drop PDFs into upload_files/, then:
python data_storage/file_retrieve/create_db.py add         # ingest all PDFs in upload_files/
python data_storage/file_retrieve/create_db.py add -u      # re-ingest (overwrite existing)
python data_storage/file_retrieve/create_db.py delete report.pdf
python data_storage/file_retrieve/create_db.py init        # wipe and recreate
```

---

## memory_data/

**What:** Runtime session data — written and read automatically by the app.  
**Who writes:** Streamlit UI and agent graph nodes.  
**Who reads:** Agent graph nodes (context build-up, memory read/write).  
**Storage:** Local ChromaDB at `memory_data/chroma/`.

```
memory_data/
└── chroma/             # Local ChromaDB, two collections:
                        #   agent_memory  — session turns, facts, entities, traces
                        #   chat_history  — long-term conversation history
```

No admin script needed — the app manages this automatically.  
To clear all session memory, delete the contents of `memory_data/chroma/`.
