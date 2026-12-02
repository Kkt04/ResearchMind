import logging
import os
from typing import Any, Optional

from app.core.config import settings

logger = logging.getLogger(__name__)

DATASET_NAME = "researchmind_papers"

# Ensure Cognee resolves storage directories outside site-packages before importing
os.environ.setdefault("DATA_ROOT_DIRECTORY", os.path.abspath(settings.cognee_data_dir))
os.environ.setdefault("SYSTEM_ROOT_DIRECTORY", os.path.abspath(settings.cognee_system_dir))

try:
    import cognee
    COGNEE_SDK_AVAILABLE = True
except ImportError:
    cognee = None  # type: ignore
    COGNEE_SDK_AVAILABLE = False


def is_cognee_available() -> bool:
    return bool(settings.cognee_enabled and COGNEE_SDK_AVAILABLE)


async def init_cognee() -> bool:
    """Initialize Cognee storage directories and optional LLM/cloud config."""
    if not is_cognee_available():
        logger.info("Cognee disabled or SDK not installed; running with MongoDB retrieval fallback")
        return False

    try:
        data_dir = os.path.abspath(settings.cognee_data_dir)
        system_dir = os.path.abspath(settings.cognee_system_dir)
        os.makedirs(data_dir, exist_ok=True)
        os.makedirs(system_dir, exist_ok=True)

        if hasattr(cognee.config, "data_root_directory"):
            cognee.config.data_root_directory(data_dir)
        if hasattr(cognee.config, "system_root_directory"):
            cognee.config.system_root_directory(system_dir)

        if settings.cognee_api_key and hasattr(cognee.config, "set_vector_db_key"):
            cognee.config.set_vector_db_key(settings.cognee_api_key)

        if hasattr(cognee.config, "set_llm_config"):
            if settings.anthropic_api_key:
                cognee.config.set_llm_config(
                    {
                        "llm_provider": "anthropic",
                        "llm_model": settings.llm_model,
                        "llm_api_key": settings.anthropic_api_key,
                    }
                )
            elif settings.groq_api_key:
                cognee.config.set_llm_config(
                    {
                        "llm_provider": "custom",
                        "llm_model": f"groq/{settings.groq_model}",
                        "llm_api_key": settings.groq_api_key,
                    }
                )

        logger.info(
            "Cognee initialized",
            extra={"extra_fields": {"data_dir": data_dir, "system_dir": system_dir}},
        )
        return True
    except Exception as exc:
        logger.warning(
            "Cognee initialization warning",
            extra={"extra_fields": {"error": str(exc)}},
        )
        return False


def _has_cognee_llm_key() -> bool:
    return bool(settings.anthropic_api_key or settings.groq_api_key or settings.cognee_api_key)


async def remember_paper(paper_id: str, content: str, metadata: dict[str, Any]) -> bool:
    """Add paper content to Cognee and run cognify() to build graph + vector memory."""
    if not is_cognee_available() or not _has_cognee_llm_key():
        logger.info(
            "Skipping Cognee indexing (disabled or no LLM key configured)",
            extra={"extra_fields": {"paper_id": paper_id}},
        )
        return False

    try:
        structured_content = (
            f"PAPER_ID: {paper_id}\n"
            f"TITLE: {metadata.get('title', 'Unknown')}\n"
            f"AUTHORS: {metadata.get('authors', 'Unknown')}\n"
            f"YEAR: {metadata.get('year', 'Unknown')}\n"
            f"ABSTRACT: {metadata.get('abstract', '')}\n\n"
            f"FULL_CONTENT:\n{content[:40000]}"
        ).strip()

        try:
            await cognee.add(
                structured_content,
                dataset_name=DATASET_NAME,
                node_set=[f"paper:{paper_id}"],
            )
        except TypeError:
            await cognee.add(structured_content, dataset_name=DATASET_NAME)

        await cognee.cognify(datasets=[DATASET_NAME])
        logger.info(
            "Paper indexed in Cognee knowledge graph",
            extra={"extra_fields": {"paper_id": paper_id}},
        )
        return True
    except Exception as exc:
        logger.warning(
            "Cognee remember_paper failed; MongoDB chunks remain available",
            extra={"extra_fields": {"paper_id": paper_id, "error": str(exc)}},
        )
        return False


async def recall_papers(query: str, paper_ids: Optional[list[str]] = None) -> list[str]:
    """Query Cognee INSIGHTS/GRAPH_COMPLETION and return normalized text snippets."""
    if not is_cognee_available() or not _has_cognee_llm_key():
        return []

    try:
        context_filter = ""
        if paper_ids:
            context_filter = f" Focus on PAPER_IDs: {', '.join(paper_ids)}."
        full_query = f"{query}{context_filter}"

        search_type = getattr(cognee.SearchType, "INSIGHTS", None) or getattr(
            cognee.SearchType, "GRAPH_COMPLETION", None
        )
        try:
            results = await cognee.search(query_type=search_type, query_text=full_query)
        except TypeError:
            results = await cognee.search(search_type, full_query)

        if not results:
            return []
        if isinstance(results, list):
            return [str(r) for r in results if r]
        return [str(results)]
    except Exception as exc:
        logger.warning(
            "Cognee recall_papers non-fatal fallback",
            extra={"extra_fields": {"error": str(exc)}},
        )
        return []


async def improve_paper(paper_id: str, feedback: str, rating: int) -> bool:
    """Record user rating/feedback into Cognee and update graph memory."""
    if not is_cognee_available() or not _has_cognee_llm_key():
        return False

    try:
        feedback_content = (
            f"USER_FEEDBACK for PAPER_ID: {paper_id}\n"
            f"CREDIBILITY_RATING: {rating}/5\n"
            f"FEEDBACK: {feedback}"
        ).strip()
        await cognee.add(feedback_content, dataset_name=DATASET_NAME)
        await cognee.cognify(datasets=[DATASET_NAME])
        if hasattr(cognee, "memify"):
            try:
                await cognee.memify(datasets=[DATASET_NAME])
            except Exception:
                pass
        logger.info(
            "Feedback applied in Cognee",
            extra={"extra_fields": {"paper_id": paper_id, "rating": rating}},
        )
        return True
    except Exception as exc:
        logger.warning(
            "Cognee improve_paper failed",
            extra={"extra_fields": {"paper_id": paper_id, "error": str(exc)}},
        )
        return False


async def forget_paper(paper_id: str) -> bool:
    """Remove paper data from Cognee when supported by the SDK."""
    if not is_cognee_available():
        return False

    try:
        if hasattr(cognee, "datasets") and hasattr(cognee.datasets, "list_datasets"):
            datasets = await cognee.datasets.list_datasets()
            for ds in datasets or []:
                ds_id = getattr(ds, "id", None)
                ds_name = getattr(ds, "name", None)
                if ds_name == DATASET_NAME and ds_id and hasattr(cognee.datasets, "list_data"):
                    data_items = await cognee.datasets.list_data(ds_id)
                    for item in data_items or []:
                        raw = f"{getattr(item, 'name', '')} {getattr(item, 'raw_data_location', '')}"
                        if paper_id in raw and hasattr(cognee, "delete"):
                            await cognee.delete(data_id=item.id, dataset_id=ds_id)
                            logger.info(
                                "Deleted paper from Cognee dataset",
                                extra={"extra_fields": {"paper_id": paper_id}},
                            )
                            return True
        logger.info(
            "Forget completed (paper removed from MongoDB; Cognee node pruning skipped/not matched)",
            extra={"extra_fields": {"paper_id": paper_id}},
        )
        return True
    except Exception as exc:
        logger.warning(
            "Cognee forget_paper warning",
            extra={"extra_fields": {"paper_id": paper_id, "error": str(exc)}},
        )
        return False


async def recall_for_review(focus_area: str = "") -> list[str]:
    query = (
        "Retrieve all papers with their main methodology, datasets used, key findings, "
        "accuracy metrics, stated limitations, research gaps, and cross-paper relationships. "
        f"{f'Focus area: {focus_area}' if focus_area else ''}"
    ).strip()
    return await recall_papers(query)
