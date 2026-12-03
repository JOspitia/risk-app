const CONFIDENCE_LABELS: Record<string, string> = {
  high: 'High',
  medium: 'Medium',
  low: 'Low',
}

/** Maps a contract value to its English display label. */
export function confidenceLabel(confidence: string): string {
  return CONFIDENCE_LABELS[confidence.toLocaleLowerCase()] ?? confidence
}
