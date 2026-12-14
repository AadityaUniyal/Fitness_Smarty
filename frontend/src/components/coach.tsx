import type { Confidence } from '@/lib/types';
import { Badge } from './ui';

export const CONFIDENCE_TEXT: Record<Confidence, string> = {
  high: 'Your food logs and weigh-ins agree closely, so this estimate is reliable.',
  medium: 'Estimated from your own data. It may still shift by a hundred calories or so.',
  low: 'Mostly the standard formula for now. Keep logging and weighing in to replace it with your own data.',
};

export function ConfidenceBadge({ confidence }: { confidence: Confidence }) {
  const tone = confidence === 'high' ? 'accent' : confidence === 'medium' ? 'neutral' : 'warn';
  const label = { high: 'High confidence', medium: 'Medium confidence', low: 'Low confidence' }[confidence];
  return <Badge tone={tone}>{label}</Badge>;
}
