"""
Dynamic plugin discovery and router loader for aiogram.

Automatically scans the modules/ directory and includes all valid
aiogram Routers found.
"""
import importlib
import inspect
from pathlib import Path
from typing import List, Type

from aiogram import Router

from utils.logger import get_logger

logger = get_logger(__name__)


class RouterLoader:
    """
    Dynamic router loader that discovers and loads aiogram routers
    from the modules directory.
    """
    
    def __init__(self, modules_dir: str = "modules"):
        self.modules_dir = Path(modules_dir)
        self._routers: List[Router] = []
    
    def discover_routers(self) -> List[Router]:
        """
        Discover all aiogram Routers in the modules directory.
        
        Scans all Python files in the modules directory and extracts
        any module-level variables that are instances of aiogram.Router.
        
        Returns:
            List of discovered Router instances
        """
        if not self.modules_dir.exists():
            logger.warning(f"Modules directory {self.modules_dir} does not exist")
            return []
        
        # Find all Python files in modules directory (excluding __init__.py and private files)
        module_files = [
            f for f in self.modules_dir.glob("*.py")
            if f.name != "__init__.py" and not f.name.startswith("_")
        ]
        
        logger.info(f"Discovering routers in {len(module_files)} module files")
        
        for module_file in module_files:
            module_name = f"modules.{module_file.stem}"
            
            try:
                # Import the module
                module = importlib.import_module(module_name)
                logger.debug(f"Imported module: {module_name}")
                
                # Find all Router instances in the module
                for name, obj in inspect.getmembers(module):
                    if isinstance(obj, Router):
                        logger.info(f"Discovered router '{name}' in module {module_name}")
                        self._routers.append(obj)
                
            except Exception as e:
                logger.error(f"Failed to load module {module_name}: {e}")
                raise
        
        logger.info(f"Total routers discovered: {len(self._routers)}")
        return self._routers
    
    def get_routers(self) -> List[Router]:
        """Get the list of discovered routers."""
        return self._routers.copy()
    
    def include_all(self, main_router: Router) -> None:
        """
        Include all discovered routers into a main router.
        
        Args:
            main_router: The main router to include all discovered routers into
        """
        if not self._routers:
            self.discover_routers()
        
        for router in self._routers:
            main_router.include_router(router)
            logger.info(f"Included router: {router}")


def create_main_router() -> Router:
    """
    Create and configure the main application router with all discovered sub-routers.
    
    Returns:
        Configured main Router instance
    """
    main_router = Router(name="main")
    loader = RouterLoader()
    loader.include_all(main_router)
    
    return main_router


# Convenience function for bot_main.py
def load_all_routers() -> List[Router]:
    """Load and return all discovered routers."""
    loader = RouterLoader()
    return loader.discover_routers()
