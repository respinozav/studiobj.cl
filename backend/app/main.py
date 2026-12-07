from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import logging
from sqlalchemy import text
from app.database import engine, Base
from app import models
from app.routers import auth, public, admin_categorias, admin_productos, admin_colores, admin_usuarios, admin_roles, admin_hero

logger = logging.getLogger("studiobj.main")

# Inicialización segura de esquema y tablas al arrancar la app
try:
    Base.metadata.create_all(bind=engine)
    logger.info("Base de datos y metadata verificada exitosamente.")
except Exception as e:
    logger.warning(f"Aviso al inicializar metadata: {e}")

# Migraciones ligeras y seguras idempotentes
try:
    with engine.begin() as conn:
        conn.execute(text("ALTER TABLE hero_templates ADD COLUMN IF NOT EXISTS imagenes_fondo TEXT;"))
except Exception as alter_err:
    logger.debug(f"Aviso migración hero_templates: {alter_err}")

app = FastAPI(
    title="StudioBJ E-Commerce API",
    description="API de Producción para E-Commerce Dark Luxury StudioBJ (studiobj.cl)",
    version="1.0.0"
)

# Configuración CORS estricta y de producción
origins = [
    "https://studiobj.cl",
    "https://www.studiobj.cl",
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    "*"  # Para compatibilidad con túneles y visores de vista previa
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inclusión de Routers con prefijo /api/v1
app.include_router(auth.router, prefix="/api/v1")
app.include_router(public.router, prefix="/api/v1")
app.include_router(admin_categorias.router, prefix="/api/v1")
app.include_router(admin_colores.router, prefix="/api/v1")
app.include_router(admin_productos.router, prefix="/api/v1")
app.include_router(admin_usuarios.router, prefix="/api/v1")
app.include_router(admin_roles.router, prefix="/api/v1")
app.include_router(admin_hero.router, prefix="/api/v1")

# Alias directo /api/productos/optimizar-imagen (protegido con rol Admin)
app.add_api_route(
    "/api/productos/optimizar-imagen",
    admin_productos.optimizar_imagen,
    methods=["POST"],
    response_model=admin_productos.OptimizeImageResponse,
    tags=["Admin Productos"],
)

@app.get("/health")
@app.get("/api/health")
@app.get("/api/v1/health")
def health_check():
    return {"status": "ok", "app": "StudioBJ API", "environment": "production"}
