"""Project brain: central interface to query and update project memory."""
from .memory_manager import load_json, save_json, timestamped_update
from .context_builder import build_context

PROJECT_BRAIN_FILE = 'project_brain.json'

class ProjectBrain:
    def __init__(self):
        self._file = PROJECT_BRAIN_FILE

    def load_project_brain(self):
        """Return the current project brain data (or a default structure)."""
        default = {
            'project_name': None,
            'created_at': None,
            'notes': [],
            'modules': {},
            '_meta': {}
        }
        data = load_json(self._file, default=default)
        return data

    def update_project_brain(self, updates: dict):
        """Shallow-merge updates into project brain and persist.
        Returns the updated brain."""
        brain = self.load_project_brain() or {}
        # shallow merge
        for k, v in updates.items():
            brain[k] = v
        brain = timestamped_update(brain)
        save_json(self._file, brain)
        return brain

    def get_project_context(self):
        """Return a runtime context assembled from memory and environment."""
        return build_context()


if __name__ == '__main__':
    import json
    pb = ProjectBrain()
    print('Current project brain:')
    print(json.dumps(pb.load_project_brain(), indent=2))
    print('\nRuntime context snapshot:')
    print(json.dumps(pb.get_project_context(), indent=2))
