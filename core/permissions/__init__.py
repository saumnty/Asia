"""Motor de permisos de Asia 2.0 (docs/DISENO_PERMISOS.md)."""
from core.permissions.answers import Answer, parse_answer
from core.permissions.engine import Decision, Grant, PermissionEngine, Result
from core.permissions.rules import (DINERO, EJECUTAR, ESCRIBIR, LEER, LEVELS, LIBRE, PREGUNTAR, PROHIBIDO, RED,
                                    Request, Rule)

__all__ = ["Answer", "parse_answer", "Decision", "Grant", "PermissionEngine", "Result", "Request", "Rule",
           "LIBRE", "PREGUNTAR", "PROHIBIDO", "LEER", "ESCRIBIR", "EJECUTAR", "RED", "DINERO", "LEVELS"]
