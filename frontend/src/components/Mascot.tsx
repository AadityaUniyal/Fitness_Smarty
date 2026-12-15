// Dabbu, the tiffin-box buddy: a three-tier dabba whose face reacts to what's happening.
export type Mood = 'happy' | 'waving' | 'cheering' | 'thinking' | 'sleepy' | 'worried';

interface Props {
  mood?: Mood;
  size?: number;
  className?: string;
  /** Gentle idle bobbing; off for small inline uses. */
  animate?: boolean;
  title?: string;
}

const INK = '#121212';

const MOOD_WORDS: Record<Mood, string> = {
  happy: 'smiling',
  waving: 'waving hello',
  cheering: 'cheering',
  thinking: 'thinking',
  sleepy: 'sleepy',
  worried: 'looking worried',
};

export function Mascot({ mood = 'happy', size = 120, className, animate = true, title }: Props) {
  const label = title ?? `Dabbu the tiffin box, ${MOOD_WORDS[mood]}`;
  return (
    <svg
      viewBox="0 0 140 150"
      width={size}
      height={(size * 150) / 140}
      {...(title === '' ? { 'aria-hidden': true } : { role: 'img', 'aria-label': label })}
      className={className}
    >
      <g className={animate ? 'animate-bob' : undefined} style={{ transformOrigin: '70px 140px' }}>
        <Arms mood={mood} />
        {/* handle and side clamps */}
        <path d="M46 34 C46 8, 94 8, 94 34" fill="none" stroke={INK} strokeWidth="6" strokeLinecap="round" />
        <rect x="24" y="38" width="7" height="92" rx="3.5" fill="#d9d9d9" stroke={INK} strokeWidth="3" />
        <rect x="109" y="38" width="7" height="92" rx="3.5" fill="#d9d9d9" stroke={INK} strokeWidth="3" />
        {/* three tiers */}
        <rect x="30" y="34" width="80" height="30" rx="9" fill="#3b5bff" stroke={INK} strokeWidth="4" />
        <rect x="30" y="64" width="80" height="38" rx="9" fill="#fffdf5" stroke={INK} strokeWidth="4" />
        <rect x="30" y="102" width="80" height="30" rx="9" fill="#ff5ca8" stroke={INK} strokeWidth="4" />
        <path d="M38 44 h18" stroke="#fffdf5" strokeWidth="4" strokeLinecap="round" opacity="0.7" />
        <path d="M38 112 h12" stroke="#fffdf5" strokeWidth="4" strokeLinecap="round" opacity="0.7" />
        {/* shadow */}
        <ellipse cx="70" cy="144" rx="38" ry="4" fill={INK} opacity="0.12" />
        <Face mood={mood} />
        <Extras mood={mood} />
      </g>
    </svg>
  );
}

function Face({ mood }: { mood: Mood }) {
  const blush = (
    <>
      <ellipse cx="46" cy="88" rx="6" ry="3.5" fill="#ff5ca8" opacity="0.55" />
      <ellipse cx="94" cy="88" rx="6" ry="3.5" fill="#ff5ca8" opacity="0.55" />
    </>
  );
  const blinkEyes = (dx = 0, dy = 0) => (
    <g className="animate-blink" style={{ transformBox: 'fill-box', transformOrigin: 'center' }}>
      <ellipse cx={56 + dx} cy={80 + dy} rx="4.2" ry="5.2" fill={INK} />
      <ellipse cx={84 + dx} cy={80 + dy} rx="4.2" ry="5.2" fill={INK} />
    </g>
  );
  switch (mood) {
    case 'cheering':
      return (
        <g>
          <path d="M50 81 q6 -8 12 0 M78 81 q6 -8 12 0" fill="none" stroke={INK} strokeWidth="4" strokeLinecap="round" />
          <path d="M58 88 q12 14 24 0 z" fill={INK} />
          <path d="M64 93 q6 4 12 0" fill="#ff5ca8" />
          {blush}
        </g>
      );
    case 'thinking':
      return (
        <g>
          {blinkEyes(3, -2)}
          <path d="M64 92 h12" stroke={INK} strokeWidth="4" strokeLinecap="round" />
          {blush}
        </g>
      );
    case 'sleepy':
      return (
        <g>
          <path d="M51 81 q5 4 10 0 M79 81 q5 4 10 0" fill="none" stroke={INK} strokeWidth="4" strokeLinecap="round" />
          <ellipse cx="70" cy="92" rx="4" ry="3.2" fill={INK} />
          {blush}
        </g>
      );
    case 'worried':
      return (
        <g>
          <path d="M50 72 l10 3 M90 72 l-10 3" stroke={INK} strokeWidth="3.5" strokeLinecap="round" />
          {blinkEyes(0, 1)}
          <path d="M60 94 q5 -5 10 0 q5 5 10 0" fill="none" stroke={INK} strokeWidth="4" strokeLinecap="round" />
          {blush}
        </g>
      );
    default:
      return (
        <g>
          {blinkEyes()}
          <path d="M60 89 q10 10 20 0" fill="none" stroke={INK} strokeWidth="4" strokeLinecap="round" />
          {blush}
        </g>
      );
  }
}

function Arms({ mood }: { mood: Mood }) {
  const arm = { fill: 'none', stroke: INK, strokeWidth: 5, strokeLinecap: 'round' as const };
  const hand = (cx: number, cy: number) => <circle cx={cx} cy={cy} r="6" fill="#fffdf5" stroke={INK} strokeWidth="3.5" />;
  if (mood === 'cheering') {
    return (
      <g>
        <path d="M30 80 Q14 64 12 44" {...arm} />
        {hand(12, 40)}
        <path d="M110 80 Q126 64 128 44" {...arm} />
        {hand(128, 40)}
      </g>
    );
  }
  if (mood === 'waving') {
    return (
      <g>
        <path d="M30 86 Q18 96 14 108" {...arm} />
        {hand(14, 112)}
        <g className="animate-wave" style={{ transformOrigin: '110px 82px' }}>
          <path d="M110 82 Q126 70 128 52" {...arm} />
          {hand(128, 48)}
        </g>
      </g>
    );
  }
  if (mood === 'thinking') {
    return (
      <g>
        <path d="M30 86 Q18 96 14 108" {...arm} />
        {hand(14, 112)}
        <path d="M110 86 Q120 96 104 100" {...arm} />
        {hand(100, 100)}
      </g>
    );
  }
  return (
    <g>
      <path d="M30 86 Q18 96 14 108" {...arm} />
      {hand(14, 112)}
      <path d="M110 86 Q122 96 126 108" {...arm} />
      {hand(126, 112)}
    </g>
  );
}

function Extras({ mood }: { mood: Mood }) {
  if (mood === 'thinking') {
    return (
      <g fill={INK}>
        {[0, 1, 2].map((i) => (
          <circle key={i} cx={104 + i * 11} cy={20} r="4" className="animate-float" style={{ animationDelay: `${i * 0.3}s` }} />
        ))}
      </g>
    );
  }
  if (mood === 'sleepy') {
    return (
      <g fill={INK} fontWeight="800" fontSize="16">
        <text x="104" y="28" className="animate-float">z</text>
        <text x="116" y="16" className="animate-float" style={{ animationDelay: '0.8s' }}>z</text>
      </g>
    );
  }
  if (mood === 'cheering') {
    return (
      <g fill="#c6f432" stroke={INK} strokeWidth="2.5" strokeLinejoin="round">
        <path d="M20 18 l3 7 7 3 -7 3 -3 7 -3 -7 -7 -3 7 -3z" className="animate-float" />
        <path d="M118 14 l2.5 6 6 2.5 -6 2.5 -2.5 6 -2.5 -6 -6 -2.5 6 -2.5z" className="animate-float" style={{ animationDelay: '0.6s' }} />
      </g>
    );
  }
  if (mood === 'happy' || mood === 'waving') {
    // a wisp of steam: the food inside is fresh
    return (
      <g fill="none" stroke={INK} strokeWidth="3" strokeLinecap="round" opacity="0.5">
        <path d="M62 30 q-4 -6 0 -12" className="animate-float" />
        <path d="M78 30 q4 -6 0 -12" className="animate-float" style={{ animationDelay: '1.1s' }} />
      </g>
    );
  }
  return null;
}
