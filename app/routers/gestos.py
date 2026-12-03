import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, ConfigDict, StrictInt, UUID4

from app.dependencias_autenticacion import sesion_actual
from app.repositories.comando_repository import CODIGOS_CONTROL, ComandoRepository
from app.repositories.control_repository import ControlRepository
from app.schemas.autenticacion import SesionActual
from app.services.movimiento_service import MovimientoService
from app.websocket.manager import crear_evento, manager

router = APIRouter(tags=["Laboratorio de gestos"])
permisos = ControlRepository()
comandos = ComandoRepository()
GESTOS_LABORATORIO = {
    1: "Avanzar", 2: "Retroceder", 3: "Girar a la derecha", 4: "Girar a la izquierda",
    5: "SUBIR_BRAZO", 6: "BAJAR_BRAZO", 9: "DETENER", 10: "Diagonal izquierda",
    11: "Diagonal derecha", 12: "Velocidad", 13: "Sonido", 15: "Luz",
}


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
    if datos.codigo not in GESTOS_LABORATORIO or datos.codigo not in CODIGOS_CONTROL:
        raise HTTPException(422, "Código fuera del catálogo de gestos del laboratorio")
    catalogo = await asyncio.to_thread(comandos.obtener_habilitados, unidad)
    nombre = next((item["nombre"] for item in catalogo if item["codigo"] == datos.codigo),
                  GESTOS_LABORATORIO[datos.codigo])
    evento = crear_evento("gesto_simulado", unidad, comando=nombre,
                          codigo=datos.codigo, id_evento=str(datos.id_evento))
    await manager.difundir(unidad, evento)
    return evento


@router.post("/vehiculos/{unidad}/sensores/movimientos", status_code=201,
             summary="Registrar en RDS un movimiento del teléfono sin enviar órdenes al dispositivo")
async def registrar_sensor(unidad: Annotated[int, Path(gt=0, le=2**31-1)], datos: Gesto,
                           sesion: Annotated[SesionActual, Depends(sesion_actual)]):
    if not await asyncio.to_thread(permisos.puede_operar, unidad, sesion.id_sesion):
        raise HTTPException(403, "Sin permiso para operar esta unidad")
    if datos.codigo not in CODIGOS_CONTROL:
        raise HTTPException(422, "Código fuera de los mandos originales")
    catalogo = await asyncio.to_thread(comandos.obtener_por_vehiculo, unidad)
    comando = next((c for c in catalogo if c["codigo"] == datos.codigo and c["activo"]), None)
    if comando is None:
        raise HTTPException(422, "Falta el comando activo en el catálogo RDS de esta unidad")
    registro = await asyncio.to_thread(MovimientoService().ejecutar, unidad, comando["id_comando"], "SENSORES_5_2")
    evento = crear_evento("movimiento", unidad, comando=registro["comando"], codigo=registro["codigo"],
                          conectado=registro["conectado"], origen=registro["origen"], id_evento=str(datos.id_evento))
    await manager.difundir(unidad, evento)
    return evento
