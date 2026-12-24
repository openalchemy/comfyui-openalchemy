from .oa_grid import routes  # noqa: F401  (registers the sign-in routes)
from .oa_grid.nodes import OpenAlchemyExtension

WEB_DIRECTORY = "./web"


async def comfy_entrypoint():
    return OpenAlchemyExtension()


__all__ = ["WEB_DIRECTORY", "comfy_entrypoint"]
