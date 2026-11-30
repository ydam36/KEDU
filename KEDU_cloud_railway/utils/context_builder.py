
from copy import deepcopy


DOMAIN_MAP = {
    "vocab": "vocabulary",
    "expressions": "vocabulary",
    "grammar": "grammar",
    "sentence": "writing"
}


def convert_concept_chunk(chunk):

    metadata = chunk["metadata"]

    return {
        "chunk_id": chunk["id"],
        "book_id": metadata["source"],
        "unit_id": (
            f'{metadata["level"]}_{metadata["unit"]}'
        ),
        "domain": DOMAIN_MAP[metadata["type"]],
        "targets": [chunk["id"]],
        "content_summary": chunk["page_content"],
        "entries": [
            {
                "concept": metadata["concept"],
                "content": chunk["page_content"]
            }
        ],
        "pdf_pages": [],
        "printed_pages": [],
        "verification_method": "concept_db_id_lookup",
        "teacher_approved": False,
        "unit_title": "",
        "register": {
            "modality": "unspecified",
            "speech_level": "unspecified"
        },
        "content_kind": "user_db_entry"
    }


def build_level_profile(state, concepts, config):

    profile = deepcopy(
        config.get_level_profile()
    )

    profile.update({

        "profile_id": state["session_id"],

        "curriculum_stage": state["level"],

        "allowed_book_ids": sorted({
            chunk["metadata"]["source"]
            for chunk in concepts
        }),

        "learned_unit_ids": [],

        "allowed_target_ids": [
            chunk["id"]
            for chunk in concepts
        ],

        "prerequisite_vocabulary": [],

        "prerequisite_grammar": [],

        "allowed_support": [],

        "teacher_approved": False,

        "official_topik_level": None,

        "prerequisite_source": (
            "Prerequisite learning history not provided"
        )
    })

    return profile
