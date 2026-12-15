import json
from typing import List, Optional

import uvicorn
from fastapi import FastAPI, Request
from pydantic import BaseModel
from contextlib import asynccontextmanager

from detector import Detector


class LawLink(BaseModel):
    law_id: Optional[int] = None
    article: Optional[str] = None
    point_article: Optional[str] = None
    subpoint_article: Optional[str] = None


class LinksResponse(BaseModel):
    links: List[LawLink]


class TextRequest(BaseModel):
    text: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    with open("law_aliases.json", "r", encoding="utf-8") as file:
        codex_aliases = json.load(file)
    
    app.state.detector = Detector(codex_aliases)
    print("🚀 Сервис запускается...")
    yield
    # Shutdown
    print("🛑 Сервис завершается...")


app = FastAPI(
    title="Law Links Service",
    description="Cервис для выделения юридических ссылок из текста",
    version="1.0.0",
    lifespan=lifespan
)


@app.post("/detect")
async def get_law_links(data: TextRequest, request: Request) -> LinksResponse:
    """
    Принимает текст и возвращает список юридических ссылок
    """
    return LinksResponse(links=request.app.state.detector.detect(data.text))


@app.get("/health")
async def health_check():
    """
    Проверка состояния сервиса
    """
    return {"status": "healthy"}



if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8978)