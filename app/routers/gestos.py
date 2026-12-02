import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, ConfigDict, StrictInt, UUID4

from app.dependencias_autenticacion import sesion_actual
from app.repositories.comando_repository import CODIGOS_CONTROL, ComandoRepository
from app.repositories.control_repository import ControlRepository
from app.schemas.autenticacion import SesionActual
from app.websocket.manager import crear_evento, manager

router = APIRouter(tags=["Laboratorio de gestos"])
permisos = ControlRepository()
comandos = ComandoRepository()


class Gesto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    codigo: StrictInt
    id_evento: UUID4


@router.post("/vehiculos/{unidad}/laboratorio/gestos", status_code=201,
             summary="Publicar un gesto simulado en WSS, sin accionar el vehículo")
async def publicar_gesto(unidad: Annotated[int, Path(gt=0, le=2**31-1)], datos: Gesto,
                         sesion: Annotated[SesionActual, Depends(sesion_actual)]):
    if not await asyncio.to_thread(permisos.puede_operar, unidad, sesion.id_sesion):
        raise HTTPException(403, "Sin permiso para operar esta unidad")
    catalogo = await asyncio.to_thread(comandos.obtener_habilitados, unidad)
    comando = next((item for item in catalogo if item["codigo"] == datos.codigo), None)
    if datos.codigo not in CODIGOS_CONTROL or comando is None:
        raise HTTPException(422, "Comando fuera del catálogo habilitado de la unidad")
    evento = crear_evento("gesto_simulado", unidad, comando=comando["nombre"],
                          codigo=datos.codigo, id_evento=str(datos.id_evento))
    await manager.difundir(unidad, evento)
    return evento
