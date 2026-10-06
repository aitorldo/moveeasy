"""Cableado de los adaptadores del asistente que comparten la API y los comandos (spec 07a D-A9).

Es parte de la composición: aquí, y solo aquí, se elige entre el adaptador *fake* (dev: sin red ni
claves) y el real (pro). `application` no conoce el entorno.
"""

from pydantic import SecretStr

from moveeasy.application.assistant.ports import EmbeddingClient
from moveeasy.infrastructure.config import ConfigurationError
from moveeasy.infrastructure.fake_embeddings import HashingEmbeddingClient
from moveeasy.infrastructure.gemini_embeddings import GeminiEmbeddingClient
from moveeasy.infrastructure.gemini_vision import create_gemini_client


def build_embedding_client(
    app_env: str, api_key: SecretStr | None, model: str, dimension: int
) -> EmbeddingClient:
    if app_env != "pro":
        return HashingEmbeddingClient(dimension)
    if api_key is None:  # Settings ya lo exige en pro; defensa por si se construye a mano
        raise ConfigurationError("Configuración inválida: GEMINI_API_KEY: falta (obligatoria)")
    return GeminiEmbeddingClient(create_gemini_client(api_key.get_secret_value()), model, dimension)
