/** Une nombres de clase, ignorando valores falsos. (Sin tailwind-merge: la lista de dependencias es cerrada.) */
export function cn(...clases: Array<string | false | null | undefined>): string {
  return clases.filter(Boolean).join(' ');
}
