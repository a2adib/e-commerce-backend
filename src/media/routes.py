from typing import Optional

from fastapi import APIRouter, Depends, UploadFile, File, Query
from sqlmodel.ext.asyncio.session import AsyncSession

from src.database import get_session
from src.common.exceptions import http_400
from src.common.response import StandardResponse
from src.common.filters import PaginationParams
from src.auth.dependencies import require_admin
from src.auth.models import User
from src.media.schemas import MediaUploadResponse
from src.media.services import (
    upload_media_service,
    list_media_gallery_service,
)

MAX_MEDIA_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_PREFIX = "image/"

router = APIRouter(
    prefix="/media",
    tags=["Media"],
    dependencies=[Depends(require_admin)],
)


@router.post(
    "/upload",
    response_model=StandardResponse[MediaUploadResponse],
    status_code=201,
)
async def upload_media(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(require_admin),
) -> StandardResponse[MediaUploadResponse]:
    mime_type = file.content_type or "application/octet-stream"
    if not mime_type.startswith(ALLOWED_IMAGE_PREFIX):
        raise http_400("Only image uploads are allowed", code="INVALID_FILE_TYPE")

    contents = await file.read()
    if not contents:
        raise http_400("Uploaded file is empty", code="EMPTY_FILE")
    if len(contents) > MAX_MEDIA_BYTES:
        raise http_400("File exceeds maximum 5MB upload limit", code="FILE_TOO_LARGE")

    asset = await upload_media_service(
        session, file.filename or "untitled.jpg", contents, mime_type, current_user.id
    )
    return StandardResponse(
        message="File uploaded successfully",
        data=MediaUploadResponse(
            public_id=asset.public_id,
            filename=asset.filename,
            url=asset.url,
            mime_type=asset.mime_type,
            size_bytes=asset.size_bytes,
            uploaded_by=current_user.public_id,
        ),
    )


@router.get(
    "/gallery",
    response_model=StandardResponse[list[MediaUploadResponse]],
)
async def list_media_gallery(
    pagination: PaginationParams = Depends(),
    mime_type: Optional[str] = Query(None, description="Filter by mime type prefix (e.g. image)"),
    session: AsyncSession = Depends(get_session),
) -> StandardResponse[list[MediaUploadResponse]]:
    assets, total = await list_media_gallery_service(
        session, pagination.page, pagination.page_size, mime_type
    )
    return StandardResponse(
        data=[
            MediaUploadResponse(
                public_id=a.public_id,
                filename=a.filename,
                url=a.url,
                mime_type=a.mime_type,
                size_bytes=a.size_bytes,
                uploaded_by=a.uploader.public_id if a.uploader else None,
            )
            for a in assets
        ],
    )
