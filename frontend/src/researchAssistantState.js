export function resolveActiveProjectId(selectedProjectId, editableProjects) {
  if (selectedProjectId === '') return ''
  return editableProjects.some((project) => String(project.id) === selectedProjectId)
    ? selectedProjectId
    : String(editableProjects[0]?.id ?? '')
}
