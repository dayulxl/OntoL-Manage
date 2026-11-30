"""Rebuild the Chroma ontology index from the configured graph database."""

import asyncio

from business.ontology.onto_index_service import rebuildIndex, searchOntology
from config.settings import get_settings
from infrastructure.chromadb import get_collection
from infrastructure.graph.neo4j import close_driver, create_driver


async def main() -> None:
    settings = get_settings()
    await create_driver(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password or "")
    try:
        count = await rebuildIndex()
        collection = get_collection("ontol_ontology_knowledge")
        print(f"indexed={count} collection_count={collection.count()}")
        sample = collection.get(limit=1, include=["metadatas"])
        names = [item.get("name", "") for item in sample.get("metadatas", []) if item]
        if names and names[0]:
            print(f"search_results={len(searchOntology(names[0], nResults=3))}")
    finally:
        await close_driver()


if __name__ == "__main__":
    asyncio.run(main())
