// Chandni, Sakhi's mascot: a crescent moon with a marigold tucked behind it. Thin plum lines and soft fills.
// Sakhi keeps its own soft illustrated look, apart from Smarty's dark training theme.
import { useId } from 'react';

export type ChandniMood = 'calm' | 'happy' | 'thinking';

const PLUM = '#3d1a35';

const WORDS: Record<ChandniMood, string> = { calm: 'resting', happy: 'smiling', thinking: 'thinking' };

export function Chandni({
  mood = 'calm',
  size = 96,
  className,
  title,
}: {
  mood?: ChandniMood;
  size?: number;
  className?: string;
  /** Pass "" when the name is already next to it. */
  title?: string;
}) {
  const label = title ?? `Chandni the moon, ${WORDS[mood]}`;
  const id = useId().replace(/:/g, ''); // several on one page must not share gradient and mask ids
  return (
    <svg
      viewBox="0 0 120 120"
      width={size}
      height={size}
      className={className}
      {...(title === '' ? { 'aria-hidden': true } : { role: 'img', 'aria-label': label })}
    >
      <defs>
        <linearGradient id={`${id}-glow`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#fff6e8" />
          <stop offset="1" stopColor="#f6d9c4" />
        </linearGradient>
        <mask id={`${id}-cut`}>
          <rect width="120" height="120" fill="#fff" />
          <circle cx="80" cy="44" r="36" fill="#000" />
        </mask>
        <clipPath id={`${id}-moon`}>
          <circle cx="58" cy="62" r="44" />
        </clipPath>
      </defs>
      {/* marigold behind the tip */}
      <g transform="translate(86 78)">
        {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
          <ellipse key={a} cx="0" cy="-8" rx="5" ry="8" fill="#f2a93b" transform={`rotate(${a})`} />
        ))}
        <circle r="5" fill="#d9822b" />
      </g>
      {/* the crescent */}
      <g mask={`url(#${id}-cut)`}>
        <circle cx="58" cy="62" r="44" fill={`url(#${id}-glow)`} stroke={PLUM} strokeWidth="2.5" />
      </g>
      {/* inner edge of the crescent: the cut-out circle, drawn only where it lies inside the moon */}
      <circle cx="80" cy="44" r="36" fill="none" stroke={PLUM} strokeWidth="2.5" clipPath={`url(#${id}-moon)`} />
      {/* face, on the wide part of the crescent */}
      <g stroke={PLUM} strokeWidth="2.5" strokeLinecap="round" fill="none">
        {mood === 'happy' ? (
          <>
            <path d="M22 64 q4 -5 8 0" />
            <path d="M38 74 q4 -5 8 0" />
          </>
        ) : mood === 'thinking' ? (
          <>
            <circle cx="26" cy="63" r="1.8" fill={PLUM} />
            <circle cx="42" cy="73" r="1.8" fill={PLUM} />
          </>
        ) : (
          <>
            <path d="M22 63 q4 4 8 0" />
            <path d="M38 73 q4 4 8 0" />
          </>
        )}
        {mood === 'thinking' ? <path d="M31 86 h8" /> : <path d="M29 83 q5 5 11 2" />}
      </g>
      <ellipse cx="19" cy="74" rx="5" ry="3" fill="#e58aa3" opacity="0.5" />
      <ellipse cx="47" cy="85" rx="5" ry="3" fill="#e58aa3" opacity="0.5" />
      {/* two small stars */}
      <path d="M100 14 l2 5 5 2 -5 2 -2 5 -2 -5 -5 -2 5 -2z" fill="#f2a93b" />
      <path d="M16 18 l1.3 3.2 3.2 1.3 -3.2 1.3 -1.3 3.2 -1.3 -3.2 -3.2 -1.3 3.2 -1.3z" fill="#e58aa3" />
    </svg>
  );
}
