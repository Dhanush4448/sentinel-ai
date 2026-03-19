from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

try:
    # Preferred import path for newer LangChain versions.
    from langchain_community.vectorstores import Chroma
except Exception:  # noqa: BLE001 - compatibility shim
    from langchain_chroma import Chroma  # type: ignore

from core.config.settings import Settings

logger = logging.getLogger(__name__)


def iter_pdf_paths(input_dir: Path) -> list[Path]:
    return sorted([p for p in input_dir.rglob("*.pdf") if p.is_file()])


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest OWASP Top 10 PDFs into ChromaDB.")
    parser.add_argument("--input-dir", default="knowledge_base/inputs/owasp", help="Directory containing PDFs.")
    parser.add_argument("--persist-dir", default=None, help="Chroma persistent directory. Defaults to CHROMA_PERSIST_DIR.")
    parser.add_argument("--collection", default=None, help="Chroma collection name. Defaults to CHROMA_COLLECTION.")
    parser.add_argument("--chunk-size", type=int, default=1200)
    parser.add_argument("--chunk-overlap", type=int, default=150)
    args = parser.parse_args()

    settings = Settings()

    input_dir = Path(args.input_dir)
    if not input_dir.exists():
        raise FileNotFoundError(f"Input directory not found: {input_dir}")

    persist_dir = args.persist_dir or settings.chroma_persist_dir
    collection = args.collection or settings.chroma_collection_name

    embeddings = GoogleGenerativeAIEmbeddings(
        google_api_key=settings.gemini_api_key,
        model="models/embedding-001",
    )

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
    )

    pdf_paths = iter_pdf_paths(input_dir)
    if not pdf_paths:
        raise FileNotFoundError(f"No PDFs found in {input_dir}")

    docs = []
    for pdf in pdf_paths:
        logger.info("loading_pdf", extra={"pdf_path": str(pdf)})
        loader = PyPDFLoader(str(pdf))
        docs.extend(loader.load())

    logger.info("splitting_documents", extra={"doc_count": len(docs)})
    chunks = splitter.split_documents(docs)

    logger.info(
        "upserting_to_chroma",
        extra={"persist_dir": persist_dir, "collection": collection, "chunk_count": len(chunks)},
    )

    # The Chroma vector store wrapper will create/persist the DB automatically.
    vectorstore = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=persist_dir,
        collection_name=collection,
    )
    vectorstore.persist()

    logger.info("ingestion_complete", extra={"persist_dir": persist_dir, "collection": collection})


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()

