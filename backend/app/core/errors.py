from fastapi import HTTPException, status


class AppError(HTTPException):
    def __init__(self, code: str, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        super().__init__(status_code=status_code, detail={"code": code, "message": message})


def forbidden(message: str = "无权访问") -> AppError:
    return AppError("forbidden", message, status.HTTP_403_FORBIDDEN)


def not_found(message: str = "资源不存在") -> AppError:
    return AppError("not_found", message, status.HTTP_404_NOT_FOUND)


def conflict(message: str) -> AppError:
    return AppError("conflict", message, status.HTTP_409_CONFLICT)


def bad_request(message: str) -> AppError:
    return AppError("bad_request", message, status.HTTP_400_BAD_REQUEST)
