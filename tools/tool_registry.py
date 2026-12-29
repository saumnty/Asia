import inspect

from core.provenance import CIFRADO, Fragment, record, record_tool_result

from tools.app_tool import AppTool
from tools.file_tool import FileTool
from tools.rag_tool import RagTool
from tools.apply_changes_tool import ApplyChangesTool
from tools.debug_agent_tool import DebugAgentTool
from tools.static_analyzer_tool import StaticAnalyzerTool
from tools.project_file_selector import ProjectFileSelector
from tools.dead_code_tool import DeadCodeTool


# Parámetros que nombran un archivo, una carpeta o algo que buscar. Vacíos no significan «la carpeta actual»:
# Path("") es «.», y con eso se recorría y se abría todo lo que hubiera donde estuviera Asia.
NO_VACIOS = ("app_name", "file_path", "folder_path", "file_paths", "project_name", "project_path", "query", "question")


def _vacio(valor) -> bool:
    if isinstance(valor, str):
        return not valor.strip()

    if isinstance(valor, (list, tuple)):
        return not valor or any(_vacio(v) for v in valor)

    return False


class ToolRegistry:

    def __init__(self, provider_router=None):

        self.app_tool = AppTool()
        self.apply_changes_tool = ApplyChangesTool()
        # Comparten el cambio pendiente: "confirmar cambio" aplica también
        # las escrituras que FileTool deja pendientes.
        self.file_tool = FileTool(self.apply_changes_tool)
        self.rag_tool = RagTool()
        self.debug_agent_tool = DebugAgentTool(self, provider_router)
        self.static_analyzer_tool = StaticAnalyzerTool()
        self.project_file_selector = ProjectFileSelector()
        self.dead_code_tool = DeadCodeTool()

        self.tools = {
            "open_app": self.app_tool.open_app,
            "create_file": self.file_tool.create_file,
            "read_file": self.file_tool.read_file,
            "list_folder": self.file_tool.list_folder,
            "append_file": self.file_tool.append_file,
            "search_files": self.file_tool.search_files,
            "search_text": self.file_tool.search_text,
            "read_file_preview": self.file_tool.read_file_preview,
            "read_folder_context": self.file_tool.read_folder_context,
            "search_project_rag": self.rag_tool.search_project,
            "index_project_rag": self.rag_tool.index_project,
            "apply_change": self.apply_changes_tool.apply_pending_change,
            "cancel_change": self.apply_changes_tool.cancel_pending_change,
            "show_pending_change": self.apply_changes_tool.show_pending_change,
            "debug_project": self.debug_agent_tool.debug_project,
            "review_file_deep": self.debug_agent_tool.review_file_deep,
            "analyze_static": self.static_analyzer_tool.analyze_file,
            "analyze_folder_static": self.static_analyzer_tool.analyze_folder,
            "select_project_files": self.project_file_selector.select_files,
            "review_project_files": self.debug_agent_tool.review_project_files,
            "detect_dead_code": self.dead_code_tool.detect_dead_code,
        }

    def execute(self, action, **kwargs):

        tool = self.tools.get(action)

        if not tool:
            return f"Herramienta no disponible: {action}"

        # Los parámetros pueden venir del LLM: se validan antes de llamar
        # para no caerse por un argumento inventado o faltante.
        try:
            inspect.signature(tool).bind(**kwargs)
        except TypeError as e:
            return f"Parámetros inválidos para {action}: {e}"

        vacios = [nombre for nombre in NO_VACIOS if nombre in kwargs and _vacio(kwargs[nombre])]

        if vacios:
            return f"Parámetros inválidos para {action}: «{vacios[0]}» está vacío."

        # Un archivo que cifraste o descifraste con Asia (2.x) marca la petición como «cifrado»: nada de lo que se lea o se
        # pregunte en este turno sale a ningún proveedor.
        self._marcar_cifrado(kwargs)
        result = tool(**kwargs)

        # El contenido de archivos y del RAG queda anotado como local en la
        # petición en curso (core/provenance.py).
        record_tool_result(action, result)

        return result
    
    @staticmethod
    def _marcar_cifrado(kwargs):
        from core.x2 import cifrado_registro

        for valor in kwargs.values():
            if isinstance(valor, str) and cifrado_registro.toca_confidencial(valor):
                record(Fragment(CIFRADO, "archivo cifrado con Asia"))
                return

    def get_apply_changes_tool(self):
        return self.apply_changes_tool