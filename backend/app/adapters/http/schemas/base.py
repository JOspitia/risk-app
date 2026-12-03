"""Shared base model for the public HTTP contract."""

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Pydantic model for HTTP requests and resources.

    Field names are the public English contract names. `populate_by_name` keeps
    construction by field name working for models that also declare an explicit
    alias.
    """

    model_config = ConfigDict(populate_by_name=True)
