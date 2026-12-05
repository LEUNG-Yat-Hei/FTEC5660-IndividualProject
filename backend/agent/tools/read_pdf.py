from langchain.tools import BaseTool
from pydantic import BaseModel, Field
from typing import List, Type
import pymupdf
import pymupdf4llm
import tempfile
from agent.tools.tool_logger import tool_logger
from pathlib import Path

IMAGE_DPI = 220

class ReadPDFInput(BaseModel):
    pdf_file: str = Field(description="The file path to the PDF document.")
    pages: List[int] = Field(default_factory=list, description="List of 0-indexed page numbers to read. Empty means all pages.")

class ReadPDF(BaseTool):
    """
    When creating a custom tool by subclassing LangChain's BaseTool
    1. name and 2. description 3. _run() needed to be defined
    """
    name: str = "read_pdf"
    description: str = (
        "Converts specific pages of a PDF file into Markdown text. Each page starts with an "
        "'=== Page N of M ===' marker (N is 1-indexed; cite it as p. N). Images appear as ![](...) "
        "links; pass their file names to read_image to read them."
    )
    args_schema: Type[ReadPDFInput] = ReadPDFInput
    image_dir: Path | None = None

    @tool_logger
    def _run(self, pdf_file: str, pages: List[int] | None = None) -> str:
        pdf_path = Path(pdf_file)
        with pymupdf.open(pdf_path) as doc:
            page_count = doc.page_count
        kwargs = dict(pages=pages or None, write_images=True, dpi=IMAGE_DPI, page_chunks=True)
        if self.image_dir is None:
            with tempfile.TemporaryDirectory() as temp_dir:
                "pymupdf4llm.to_markdown does not read or analyze the actual visual content of an image"
                chunks = pymupdf4llm.to_markdown(pdf_path, image_path = temp_dir, **kwargs) 
        else:
            chunks = pymupdf4llm.to_markdown(pdf_path, image_path=str(self.image_dir), **kwargs)
        return "\n\n".join(
            f"=== Page {chunk['metadata']['page_number']} of {page_count} ===\n{chunk['text']}"
            for chunk in chunks
        )

