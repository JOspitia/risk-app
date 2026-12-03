# Project Architecture: Private Document Analysis

## 1. Overview and Requirements

* **Objective:** Web platform for uploading large private documents (~100 pages), cleaning their content (ETL), extracting structured information with an LLM, and storing the resulting records in a centralized database.
* **Scale:** ~200 users (moderate concurrency, not all at the same second).
* **Critical Requirement:** Strict document privacy. The original file and its confidential text must not be sent to public third-party APIs (such as OpenAI or Anthropic).
* **Central Storage:** Supabase (PostgreSQL + Auth + RLS) so authorized users can access and share extracted records from any browser or computer.

---

## 2. Architecture Options (Pros and Cons)

To process 100 pages while maintaining privacy, there are two main approaches (and one hybrid option):

### Option 1: 100% Local Execution in the User's Browser (Edge / WebGPU)

The computer of each person who visits the URL acts as the AI server. After accepting a consent and persistent storage notice (`Cache API` / `IndexedDB`), the browser downloads the LLM model once and runs all ETL and analysis using the user's local GPU/CPU.

* **Technical Stack:**

  * **Frontend + Local ETL:** React (Vite) + Tailwind CSS + `pdf.js` (text extraction) + `LangChain.js` (chunking).
  * **Browser LLM Engine:** **WebLLM (`@mlc-ai/web-llm`)** running in a *Web Worker* (to avoid freezing the interface) + **Transformers.js** (if local *embeddings* are required).
  * **Database:** Supabase (receives only the clean JSON records when processing is complete).
* **Pros:**

  * **Absolute privacy:** The document never leaves the user's computer.
  * **$0 cost for AI servers:** You do not pay for cloud GPUs; the 200 users provide their own hardware.
  * **Automatic scalability:** If 50 users join at once, each uses their own processor without saturating any central server.
* **Cons:**

  * **Client hardware dependency:** If a user visits from an older laptop with little RAM/VRAM or from a mobile phone, analyzing 100 pages will be very slow or may fail due to insufficient memory.
  * **Heavy first load:** The user must agree to download between 1.5 GB and 3 GB the first time they visit the URL.
  * **Browser compatibility:** Requires modern browsers with **WebGPU** support (desktop Chrome/Edge work ideally; older Safari or Firefox may require the slower CPU mode).

---

### Option 2: Private Python Backend (FastAPI) + Self-Hosted LLM

The user uploads the PDF to your own private server. Python runs a professional ETL pipeline, splits it into *chunks*, queries an LLM model installed locally on your server (without external internet access), and saves the results in Supabase.

* **Technical Stack:**

  * **Frontend:** React (Vite) + Tailwind CSS + Supabase JS SDK.
  * **Backend & ETL:** Python + **FastAPI** + `PyMuPDF` (`fitz`) / `pdfplumber` / `Docling` + `LangChain Text Splitters`.
  * **Private LLM Engine:** **Ollama** or **vLLM** running on your private server + **Pydantic / Instructor** (ensures exact JSON outputs).
  * **Database:** Supabase (PostgreSQL + RLS).
* **Pros:**

  * **Guaranteed performance:** Any user (even from a mobile phone or basic PC) can analyze 100 pages in seconds.
  * **Industrial-grade ETL:** Libraries such as `PyMuPDF` or `Docling` clean complex tables, headers, and scanned PDFs (OCR) much better than JavaScript in the browser.
  * **No user downloads:** The user visits the URL and uses the app immediately.
* **Cons:**

  * **Infrastructure cost:** Requires renting or maintaining your own server with ample RAM and/or a dedicated GPU.
  * **Queue management:** If several of the 200 users upload 100 pages at the same time, you need a task queue (e.g., Celery or Redis) to process them in order without bringing down the server.

---

### Option 3: Hybrid Architecture (Smart / Fallback)

1. The frontend automatically detects the user's hardware (`navigator.gpu`).
2. If the user's PC has a good GPU and they accept the local cache, it processes the document **100% in their browser**.
3. If the user visits from a limited device or declines the model download, the system offers to send it to the **private Python backend** (processing in RAM and deleting the file immediately).

---

## 3. Recommended LLM Models for Local Execution

If **Option 1 (Browser with WebGPU)** is chosen, models should be quantized to **4 bits (`q4f16_1`)** to balance accuracy and memory consumption:

| Model                                | Cache Size       | Minimum VRAM  | Strengths for this Project                                                                                         |
| :------------------------------------ | :---------------- | :------------- | :---------------------------------------------------------------------------------------------------------------- |
| **Gemma 4 (E2B / E4B)**         | ~1.5 GB – 2.8 GB | 3 GB – 4 GB   | Designed for *edge*/local execution, large context window (128K), and excellent Spanish comprehension. |
| **Qwen 3 (1.7B / 3B / 4B)**     | ~1.2 GB – 2.5 GB | 2.5 GB – 4 GB | Outstanding at following strict instructions and extracting data in structured JSON format.                  |
| **Llama 3.2 (3B Instruct)**     | ~1.9 GB           | ~3.5 GB        | Very stable and fast in WebLLM; ideal for per-*chunk* summaries and direct extraction.                         |
| **Phi-4 Mini / Phi-3.5 (3.8B)** | ~2.2 GB           | ~4 GB          | Strong analytical reasoning capabilities on dense technical or legal texts.                                |

> **Note on Consent and Cache:** The browser does not use *cookies* to store the model (they support only 4 KB). An explicit acceptance modal activates `navigator.storage.persist()` to store the model weights in **Cache API / IndexedDB** permanently until the user decides to clear their data.

---

## 4. Database Design and Security in Supabase

Regardless of whether ETL runs in the browser or in Python, **Supabase** acts as the single source of truth for the 200 users:

* **Recommended Plan:** **Supabase Pro ($25/month)** for production (8 GB database, no inactivity pauses, daily backups, and expanded *Connection Pooler*).
* **Privacy between users (RLS):** Enable **Row Level Security** on all tables (`auth.uid() = user_id` or filtered by `organization_id` if they work in teams) so each person sees only what they are entitled to.
* **Batch Insert:** Send all records extracted from the 100 pages in a single array request (`insert([...])`) instead of making hundreds of individual requests.

### Initial Table Schema

```sql
-- 1. Master record for each analyzed document
create table documents (
  id uuid primary key default gen_random_uuid(),
  user_id uuid references auth.users not null,
  file_name text not null,
  total_pages int,
  processing_mode text, -- 'browser_local' or 'python_server'
  status text default 'completed',
  created_at timestamptz default now()
);

-- 2. Records extracted from the document chunks
create table extracted_records (
  id uuid primary key default gen_random_uuid(),
  document_id uuid references documents(id) on delete cascade not null,
  user_id uuid references auth.users not null,
  start_page int,
  end_page int,
  category text,
  structured_data jsonb not null, -- Fields extracted by the LLM
  chunk_summary text,
  created_at timestamptz default now()
);
```

---

## 5. Data Flow (Option 1: 100% Browser + Supabase)

```
[User opens URL in their browser]
   │
   ├── 1. Signs in (Supabase Auth) and accepts the local cache notice.
   ├── 2. Browser downloads the model (e.g., Qwen 3 3B / Gemma 4 E4B) into Cache API.
   ├── 3. User selects a private PDF (100 pages) from their PC.
   ├── 4. Web Worker runs ETL (pdf.js cleans the text and splits it into chunks).
   ├── 5. WebLLM processes each chunk on the local GPU and extracts JSON.
   │      (The PDF never leaves the user's computer)
   ▼
[Supabase (PostgreSQL)]
   │
   └── 6. Frontend sends only the extracted JSON records via Batch Insert.
           Other authorized users access the data when they visit the URL.
```



Key questions to define the project before getting started:

What types of documents are they, and what are their formats? Are they digitally generated PDFs (with selectable text, such as contracts, reports, or invoices), or do they also include scanned documents as images (which would require OCR)?



What types of computers do the 200 users use? Are they modern office devices (recent laptops/desktop PCs with at least 8–16 GB of RAM), or do they access the system from very basic devices/mobile phones? (This determines whether we go 100% browser-based or need the Python backend.)



What exactly should the LLM do with the 100 pages? Extract specific fields into a table (e.g., dates, names, amounts, clauses), generate an executive summary by section, or allow chat-style questions about the document?



Visibility among the 200 users: When someone uploads and analyzes a document, should the extracted records be private to that person, visible to a specific team/department, or shared with all 200 users?


Yes, everything you describe fits perfectly into a modular, enterprise-grade architecture. Since this involves risk analysis requiring clean ETL, granular roles and permissions, dynamic configuration, and scalability, the best technical decision is to combine the best of both worlds: a robust Python backend for ETL, security, roles, and dynamic configuration, while retaining the option to run the LLM in the browser (WebGPU) or on a private server (Ollama/vLLM), depending on each user's profile.



Answers to your key requirements

User-configurable settings console:



Entirely feasible. You can store a ai_configurations table in Supabase (per user or per role/company) with fields such as: selected_model (e.g., Gemma 4 E4B, Qwen 3 4B), chunk_size_pages (e.g., 10 pages), overlap_pages (e.g., 1 page), context_window (e.g., 8192 or 32768 tokens), temperature (e.g., 0.1 for risk analysis), and execution_mode (Browser vs. Server).



In the frontend, the user sees an "AI Engine Settings" screen with sliders and selectors to update those values before starting the analysis.



Processing in 10-page blocks + Consolidation (Map-Reduce):



By splitting 100 pages into blocks of 10, you get 10 chunks. The ideal workflow for risk analysis is the Map-Reduce pattern:



Map phase: The LLM analyzes each 10-page block separately and extracts a risk summary from that fragment.



Reduce phase: Once the 10 blocks have been processed, the 10 partial summaries are passed to the LLM in one final call so it can generate the consolidated executive summary for the entire document (without saturating the context window or VRAM).



Future dynamic questions and fields:



In PostgreSQL (Supabase), instead of creating rigid columns for each question or risk, use JSONB columns and a extraction_templates table. Today, the template has only one instruction ("Generate executive risk summary"), and tomorrow you can add new questions or JSON fields from the same console without changing the code or migrating the database.



Python Framework for Roles, Permissions, and a Large Number of Users:



Recommended option (Fast and modern): FastAPI + fastapi-users + Supabase Auth (JWT). It provides very high asynchronous performance for hundreds of concurrent users, automatic schema validation, and role control (Admin, Risk Analyst, Auditor) through injectable dependencies.



Alternative option (All-in-one): Django + Django Ninja (or DRF). If you prefer a ready-made visual admin panel for managing users, groups, and complex permissions without building it from scratch, Django includes one natively and supports thousands of users.
