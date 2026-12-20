"""Fresh hosted stacks only. Never copy a working draft into the reader table."""

import os
from time import time
from uuid import uuid4

from app.schemas.posts import PublishedPost
from app.static_site import HEAD


def intent(post_id, post):
    name = os.environ["RELEASE_TABLE"]
    key = {"PK": "POST#" + post_id, "SK": "POST"}
    action = "delete" if post is None else "unpublish"
    writes = [{"Delete": {"TableName": name, "Key": key}}]
    if post and post["status"] == "published":
        action = "publish"
        public = PublishedPost(**post).model_dump(mode="json")
        writes = [
            {
                "Put": {
                    "TableName": name,
                    "Item": {**key, **public, "status": "published"},
                }
            },
            {"Put": {"TableName": name, "Item": {"PK": "PATH", "SK": post["slug"]}}},
        ]
    job = dict(
        HEAD,
        release_id="release-" + str(uuid4()),
        action=action,
        state="pending",
        revision=0,
        touched=int(time()),
    )
    # An ambiguous external routing write must be reconciled before a new
    # intent can commit. A draft save never touches this barrier.
    writes.append(
        {
            "Put": {
                "TableName": name,
                "Item": job,
                "ConditionExpression": "attribute_not_exists(promoting)",
            }
        }
    )
    return writes
