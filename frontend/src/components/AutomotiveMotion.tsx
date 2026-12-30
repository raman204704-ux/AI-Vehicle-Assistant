import { Pause, Play, Gauge, Zap, ShieldCheck, Activity } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

export interface ShowroomScene {
  id: string;
  src: string;
  title: string;
  subtitle: string;
  tag: string;
  metric: string;
  alt: string;
}

const SHOWROOM_SCENES: ShowroomScene[] = [
  {
    id: "sedan",
    src: "/media/hero-sedan.jpg",
    title: "Track Every Kilometer",
    subtitle: "Service timelines, invoice OCR, and live expense analytics for your car.",
    tag: "SEDAN & SUV",
    metric: "100K KM READY",
    alt: "Dark sports sedan with glowing LED headlights and red showroom backlight",
  },
  {
    id: "motorcycle",
    src: "/media/hero-motorcycle.jpg",
    title: "Built for Motorcycles Too",
    subtitle: "Chain intervals, oil changes, PUC renewals, and photo diagnostics for bikes.",
    tag: "2-WHEEL GARAGE",
    metric: "KA · RTO READY",
    alt: "Black street motorcycle at night with circular halo headlight and light trails",
  },
  {
    id: "cockpit",
    src: "/media/hero-cockpit.jpg",
    title: "Odometer-Aware AI Co-Pilot",
    subtitle: "Source-cited answers grounded in your exact make, year, fuel type, and km.",
    tag: "DIGITAL COCKPIT",
    metric: "REAL-TIME SSE",
    alt: "Nighttime close-up of a modern car digital instrument cluster and tachometer",
  },
  {
    id: "garage",
    src: "/media/hero-garage.jpg",
    title: "Stay Ahead of Service Day",
    subtitle: "Predictive maintenance forecasts with automated Email & WhatsApp alerts.",
    tag: "SERVICE BAY",
    metric: "ZERO SURPRISES",
    alt: "Modern matte-black automotive service bay with vehicle raised on hydraulic lift",
  },
];

export function ScrollReveal({
  children,
  delayMs = 0,
  className = "",
}: {
  children: ReactNode;
  delayMs?: number;
  className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [visible, setVisible] = useState(
    () => typeof IntersectionObserver === "undefined",
  );

  useEffect(() => {
    const node = ref.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.14 },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  return (
    <div
      ref={ref}
      className={`scroll-reveal ${visible ? "is-visible" : ""} ${className}`.trim()}
      style={{ transitionDelay: `${delayMs}ms` }}
    >
      {children}
    </div>
  );
}

export function ShowroomReel() {
  const [activeIndex, setActiveIndex] = useState(0);
  const [playing, setPlaying] = useState(true);
  const [progress, setProgress] = useState(0);

  useEffect(() => {
    if (!playing) return;
    const durationMs = 5200;
    const tickMs = 80;
    const step = (tickMs / durationMs) * 100;
    const timer = window.setInterval(() => {
      setProgress((prev) => {
        if (prev + step >= 100) {
          setActiveIndex((idx) => (idx + 1) % SHOWROOM_SCENES.length);
          return 0;
        }
        return prev + step;
      });
    }, tickMs);
    return () => window.clearInterval(timer);
  }, [playing]);

  const active = SHOWROOM_SCENES[activeIndex];

  function selectScene(index: number) {
    setActiveIndex(index);
    setProgress(0);
  }

  return (
    <div className="showroom-reel" aria-label="Interactive vehicle showroom reel">
      <div className="showroom-stage">
        {SHOWROOM_SCENES.map((scene, index) => (
          <div
            key={scene.id}
            className={`showroom-slide ${index === activeIndex ? "is-active" : ""}`}
            aria-hidden={index !== activeIndex}
          >
            <img src={scene.src} alt={scene.alt} loading={index === 0 ? "eager" : "lazy"} />
          </div>
        ))}

        <div className="showroom-vignette" />
        <div className="showroom-scanline" aria-hidden="true" />

        <div className="showroom-top-hud">
          <span className="showroom-live-pill">
            <span className={`live-dot ${playing ? "is-pulsing" : ""}`} />
            {playing ? "SHOWROOM REEL" : "PAUSED"}
          </span>
          <span className="showroom-metric-pill">{active.metric}</span>
        </div>

        <div className="showroom-bottom-hud">
          <div className="showroom-caption">
            <small>{active.tag}</small>
            <h3>{active.title}</h3>
            <p>{active.subtitle}</p>
          </div>
          <button
            type="button"
            className="showroom-play-btn"
            onClick={() => setPlaying((p) => !p)}
            aria-label={playing ? "Pause showroom reel" : "Play showroom reel"}
          >
            {playing ? <Pause size={16} /> : <Play size={16} />}
          </button>
        </div>

        <div className="showroom-progress-track" aria-hidden="true">
          <div className="showroom-progress-fill" style={{ width: `${progress}%` }} />
        </div>
      </div>

      <div className="showroom-tabs" role="tablist" aria-label="Showroom scenes">
        {SHOWROOM_SCENES.map((scene, index) => (
          <button
            key={scene.id}
            type="button"
            role="tab"
            aria-selected={index === activeIndex}
            className={`showroom-tab ${index === activeIndex ? "is-active" : ""}`}
            onClick={() => selectScene(index)}
          >
            <span className="showroom-tab-idx">0{index + 1}</span>
            <span>{scene.tag}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

export function HighwayCruiserStrip() {
  return (
    <div className="highway-strip" aria-hidden="true">
      <div className="highway-sky-glow" />
      <svg
        className="highway-svg"
        viewBox="0 0 1440 160"
        preserveAspectRatio="xMidYMax slice"
      >
        <defs>
          <linearGradient id="headlightCone" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#fde68a" stopOpacity="0.5" />
            <stop offset="45%" stopColor="#ffffff" stopOpacity="0.18" />
            <stop offset="100%" stopColor="#ffffff" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="bikeBeam" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#93c5fd" stopOpacity="0.55" />
            <stop offset="100%" stopColor="#93c5fd" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="tailGlow" x1="1" y1="0" x2="0" y2="0">
            <stop offset="0%" stopColor="#ef5b30" stopOpacity="0.6" />
            <stop offset="100%" stopColor="#ef5b30" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="carBody" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#334155" />
            <stop offset="55%" stopColor="#1e293b" />
            <stop offset="100%" stopColor="#0f172a" />
          </linearGradient>
        </defs>

        {/* Parallax distant skyline silhouette */}
        <g className="highway-skyline">
          <path
            d="M0 110 L0 86 L42 86 L42 70 L78 70 L78 92 L120 92 L120 56 L154 56 L154 90 L210 90 L210 74 L265 74 L265 94 L320 94 L320 64 L368 64 L368 95 L430 95 L430 80 L488 80 L488 94 L560 94 L560 60 L608 60 L608 92 L670 92 L670 76 L720 76 L720 110 Z"
            fill="#141e2a"
          />
          <path
            d="M720 110 L720 86 L762 86 L762 70 L798 70 L798 92 L840 92 L840 56 L874 56 L874 90 L930 90 L930 74 L985 74 L985 94 L1040 94 L1040 64 L1088 64 L1088 95 L1150 95 L1150 80 L1208 80 L1208 94 L1280 94 L1280 60 L1328 60 L1328 92 L1390 92 L1390 76 L1440 76 L1440 110 Z"
            fill="#141e2a"
          />
        </g>

        {/* Asphalt surface & lane markings */}
        <rect x="0" y="108" width="1440" height="52" fill="#0d131a" />
        <line x1="0" y1="108" x2="1440" y2="108" stroke="#283548" strokeWidth="2" />
        <line
          className="highway-dashes"
          x1="0"
          y1="134"
          x2="1440"
          y2="134"
          stroke="#475569"
          strokeWidth="3"
          strokeDasharray="36 44"
        />
        <line x1="0" y1="158" x2="1440" y2="158" stroke="#d9481f" strokeWidth="2" strokeOpacity="0.55" />

        {/* Cruising Sports Sedan */}
        <g className="cruising-car">
          {/* Light beams */}
          <polygon points="222,94 405,78 405,126 222,108" fill="url(#headlightCone)" />
          <rect x="-12" y="92" width="52" height="5" rx="2.5" fill="url(#tailGlow)" />
          {/* Shadow */}
          <ellipse cx="128" cy="118" rx="92" ry="6" fill="#000" opacity="0.55" />
          {/* Body */}
          <path
            d="M36 105 L44 88 L82 82 L120 64 C146 60 174 63 196 81 L226 89 L228 104 C228 108 224 111 219 111 L43 111 C38 111 35 108 36 105 Z"
            fill="url(#carBody)"
            stroke="#475569"
            strokeWidth="1.2"
          />
          {/* Cabin glass */}
          <path
            d="M88 81 L122 68 C144 65 166 67 183 81 Z"
            fill="#0b1220"
            stroke="#64748b"
            strokeWidth="0.9"
          />
          {/* Signal vermilion accent strip */}
          <line x1="48" y1="98" x2="212" y2="98" stroke="#ef5b30" strokeWidth="1.5" strokeOpacity="0.8" />
          {/* Headlight & Taillight */}
          <rect x="219" y="92" width="9" height="4" rx="2" fill="#fef3c7" />
          <rect x="37" y="92" width="7" height="4" rx="2" fill="#ef4444" />
          {/* Rear Alloy Wheel */}
          <g className="spinning-wheel wheel-rear-car">
            <circle cx="80" cy="110" r="14" fill="#0b1016" stroke="#64748b" strokeWidth="2.5" />
            <circle cx="80" cy="110" r="8" fill="#1e293b" stroke="#94a3b8" strokeWidth="1.2" />
            <line x1="80" y1="102" x2="80" y2="118" stroke="#cbd5e1" strokeWidth="1.4" />
            <line x1="72" y1="110" x2="88" y2="110" stroke="#cbd5e1" strokeWidth="1.4" />
            <circle cx="80" cy="110" r="2.6" fill="#ef5b30" />
          </g>
          {/* Front Alloy Wheel */}
          <g className="spinning-wheel wheel-front-car">
            <circle cx="182" cy="110" r="14" fill="#0b1016" stroke="#64748b" strokeWidth="2.5" />
            <circle cx="182" cy="110" r="8" fill="#1e293b" stroke="#94a3b8" strokeWidth="1.2" />
            <line x1="182" y1="102" x2="182" y2="118" stroke="#cbd5e1" strokeWidth="1.4" />
            <line x1="174" y1="110" x2="190" y2="110" stroke="#cbd5e1" strokeWidth="1.4" />
            <circle cx="182" cy="110" r="2.6" fill="#ef5b30" />
          </g>
        </g>

        {/* Cruising Street Motorcycle */}
        <g className="cruising-bike">
          <polygon points="104,92 228,82 228,118 104,104" fill="url(#bikeBeam)" />
          <ellipse cx="62" cy="122" rx="46" ry="5" fill="#000" opacity="0.5" />
          <path
            d="M28 106 L52 94 L72 92 L92 98 L104 90"
            fill="none"
            stroke="#cbd5e1"
            strokeWidth="3.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path d="M40 97 L66 86 L86 92 L72 103 Z" fill="#1e293b" stroke="#ef5b30" strokeWidth="1.2" />
          <circle cx="101" cy="94" r="3.2" fill="#e0f2fe" />
          <rect x="26" y="99" width="6" height="3" rx="1.5" fill="#ef4444" />
          <g className="spinning-wheel wheel-rear-bike">
            <circle cx="32" cy="113" r="12" fill="#0b1016" stroke="#94a3b8" strokeWidth="2.4" />
            <line x1="32" y1="104" x2="32" y2="122" stroke="#64748b" strokeWidth="1.3" />
            <line x1="23" y1="113" x2="41" y2="113" stroke="#64748b" strokeWidth="1.3" />
            <circle cx="32" cy="113" r="2.5" fill="#ef5b30" />
          </g>
          <g className="spinning-wheel wheel-front-bike">
            <circle cx="92" cy="113" r="12" fill="#0b1016" stroke="#94a3b8" strokeWidth="2.4" />
            <line x1="92" y1="104" x2="92" y2="122" stroke="#64748b" strokeWidth="1.3" />
            <line x1="83" y1="113" x2="101" y2="113" stroke="#64748b" strokeWidth="1.3" />
            <circle cx="92" cy="113" r="2.5" fill="#ef5b30" />
          </g>
        </g>
      </svg>
    </div>
  );
}

export function LiveGaugeCluster() {
  const [rpm, setRpm] = useState(850);
  const [speed, setSpeed] = useState(0);
  const [revving, setRevving] = useState(false);
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) window.clearInterval(timerRef.current);
    };
  }, []);

  function triggerRev() {
    if (revving) return;
    setRevving(true);
    let step = 0;
    const sequence = [
      { r: 2400, s: 22 },
      { r: 4200, s: 54 },
      { r: 6100, s: 92 },
      { r: 7450, s: 128 },
      { r: 7200, s: 134 },
      { r: 5300, s: 98 },
      { r: 3100, s: 52 },
      { r: 1600, s: 18 },
      { r: 850, s: 0 },
    ];
    timerRef.current = window.setInterval(() => {
      const point = sequence[step];
      if (!point) {
        if (timerRef.current !== null) window.clearInterval(timerRef.current);
        timerRef.current = null;
        setRevving(false);
        return;
      }
      setRpm(point.r);
      setSpeed(point.s);
      step += 1;
    }, 240);
  }

  const rpmAngle = -125 + (Math.min(rpm, 8000) / 8000) * 250;
  const speedAngle = -125 + (Math.min(speed, 180) / 180) * 250;
  const redline = rpm >= 6000;

  return (
    <div className={`gauge-cluster ${redline ? "is-redline" : ""}`}>
      <div className="gauge-cluster-top">
        <div>
          <small>INTERACTIVE TELEMETRY</small>
          <h3>Live Digital Cockpit</h3>
          <p>
            Hit <strong>Rev Engine</strong> to test the tachometer sweep and see
            how Motorly monitors vehicle health in real time.
          </p>
        </div>
        <button
          type="button"
          className={`button primary rev-button ${revving ? "is-revving" : ""}`}
          onClick={triggerRev}
          disabled={revving}
        >
          <Zap size={16} />
          {revving ? "Revving..." : "Rev Engine"}
        </button>
      </div>

      <div className="gauge-dials">
        {/* RPM Dial */}
        <div className="dial-card">
          <svg viewBox="0 0 200 165" className="dial-svg" aria-hidden="true">
            <path
              d="M32 135 A76 76 0 1 1 168 135"
              fill="none"
              stroke="#243140"
              strokeWidth="12"
              strokeLinecap="round"
            />
            <path
              d="M148 48 A76 76 0 0 1 168 135"
              fill="none"
              stroke="#e4572e"
              strokeWidth="12"
              strokeLinecap="round"
            />
            <g
              className="dial-needle"
              style={{ transform: `rotate(${rpmAngle}deg)` }}
            >
              <line x1="100" y1="104" x2="100" y2="38" stroke="#ef5b30" strokeWidth="4" strokeLinecap="round" />
            </g>
            <circle cx="100" cy="104" r="9" fill="#0d131a" stroke="#ef5b30" strokeWidth="3" />
          </svg>
          <div className="dial-readout">
            <strong>{rpm.toLocaleString()}</strong>
            <span>RPM · {redline ? "REDLINE" : "IDLE / OPTIMAL"}</span>
          </div>
        </div>

        {/* Center Telltale Console */}
        <div className="telltale-console">
          <div className="telltale-item ok">
            <ShieldCheck size={16} />
            <span>ENGINE OK</span>
          </div>
          <div className="telltale-item info">
            <Activity size={16} />
            <span>OBD-II LIVE</span>
          </div>
          <div className={`telltale-item ${redline ? "warn" : "ok"}`}>
            <Gauge size={16} />
            <span>{redline ? "HIGH RPM" : "OIL NORMAL"}</span>
          </div>
          <div className="odo-strip">
            <small>ODOMETER</small>
            <strong>025,480 km</strong>
          </div>
        </div>

        {/* Speed Dial */}
        <div className="dial-card">
          <svg viewBox="0 0 200 165" className="dial-svg" aria-hidden="true">
            <path
              d="M32 135 A76 76 0 1 1 168 135"
              fill="none"
              stroke="#243140"
              strokeWidth="12"
              strokeLinecap="round"
            />
            <path
              d="M32 135 A76 76 0 0 1 124 31"
              fill="none"
              stroke="#2563eb"
              strokeWidth="12"
              strokeLinecap="round"
              strokeOpacity="0.85"
            />
            <g
              className="dial-needle"
              style={{ transform: `rotate(${speedAngle}deg)` }}
            >
              <line x1="100" y1="104" x2="100" y2="38" stroke="#60a5fa" strokeWidth="4" strokeLinecap="round" />
            </g>
            <circle cx="100" cy="104" r="9" fill="#0d131a" stroke="#60a5fa" strokeWidth="3" />
          </svg>
          <div className="dial-readout">
            <strong>{speed}</strong>
            <span>KM/H</span>
          </div>
        </div>
      </div>
    </div>
  );
}
