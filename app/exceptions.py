from functools import wraps

from fastapi.responses import JSONResponse


def swallow(fn):
    """Turn expected failures into proper status codes instead of a blanket 500."""

    @wraps(fn)
    def inner(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except LookupError:
            return JSONResponse(status_code=404, content={"detail": "not found"})
        except ValueError as error:
            return JSONResponse(status_code=400, content={"detail": f"invalid {error}"})
        except Exception:
            return JSONResponse(status_code=500, content={"detail": "something broke"})

    return inner
