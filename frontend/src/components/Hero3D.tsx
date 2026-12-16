import { useEffect, useRef } from 'react';
import {
  AdditiveBlending,
  AmbientLight,
  BufferAttribute,
  BufferGeometry,
  Color,
  Group,
  Mesh,
  MeshStandardMaterial,
  PerspectiveCamera,
  PointLight,
  Points,
  PointsMaterial,
  Scene,
  TorusGeometry,
  WebGLRenderer,
} from 'three';

// The three goal rings (eat, protein, train) as glowing arcs, slowly turning and tilting towards the pointer.
const RINGS = [
  { radius: 1.9, arc: 0.78, color: '#d4ff3a', speed: 0.22 },
  { radius: 1.38, arc: 0.64, color: '#ff4f9a', speed: -0.3 },
  { radius: 0.86, arc: 0.52, color: '#5b84ff', speed: 0.42 },
];

const reducedMotion = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;

/**
 * A WebGL scene for the landing page. Loaded lazily (three.js is large), paused when off screen or in a background
 * tab, drawn once and left still when the visitor prefers reduced motion. Renders nothing if WebGL is missing.
 */
export default function Hero3D({ className }: { className?: string }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let renderer: WebGLRenderer;
    try {
      renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'low-power' });
    } catch {
      return; // no WebGL: the CSS glow behind the hero is enough
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setClearColor(0x000000, 0);
    el.appendChild(renderer.domElement);
    renderer.domElement.setAttribute('aria-hidden', 'true');

    const scene = new Scene();
    const camera = new PerspectiveCamera(38, 1, 0.1, 100);
    camera.position.set(0, 0, 7.2);

    scene.add(new AmbientLight(0xffffff, 0.35));
    const key = new PointLight(0xffffff, 40, 30);
    key.position.set(3, 4, 6);
    scene.add(key);
    const rim = new PointLight(0x5b84ff, 25, 30);
    rim.position.set(-4, -3, 2);
    scene.add(rim);

    const group = new Group();
    scene.add(group);
    const disposables: { dispose: () => void }[] = [];
    const arcs = RINGS.map((r) => {
      const geometry = new TorusGeometry(r.radius, 0.13, 32, 220, Math.PI * 2 * r.arc);
      const material = new MeshStandardMaterial({
        color: new Color(r.color),
        emissive: new Color(r.color),
        emissiveIntensity: 0.55,
        metalness: 0.35,
        roughness: 0.28,
      });
      const track = new Mesh(
        new TorusGeometry(r.radius, 0.13, 16, 160),
        new MeshStandardMaterial({ color: new Color(r.color), transparent: true, opacity: 0.12, roughness: 0.6 }),
      );
      const mesh = new Mesh(geometry, material);
      group.add(track, mesh);
      disposables.push(geometry, material, track.geometry, track.material as MeshStandardMaterial);
      return { mesh, speed: r.speed };
    });

    // A loose field of faint particles for depth.
    const count = 420;
    const positions = new Float32Array(count * 3);
    for (let i = 0; i < count; i++) {
      const radius = 3 + Math.random() * 6;
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      positions[i * 3] = radius * Math.sin(phi) * Math.cos(theta);
      positions[i * 3 + 1] = radius * Math.sin(phi) * Math.sin(theta);
      positions[i * 3 + 2] = radius * Math.cos(phi) - 4;
    }
    const dustGeometry = new BufferGeometry();
    dustGeometry.setAttribute('position', new BufferAttribute(positions, 3));
    const dustMaterial = new PointsMaterial({
      color: 0xd4ff3a,
      size: 0.035,
      transparent: true,
      opacity: 0.55,
      blending: AdditiveBlending,
      depthWrite: false,
    });
    const dust = new Points(dustGeometry, dustMaterial);
    scene.add(dust);
    disposables.push(dustGeometry, dustMaterial);

    const resize = () => {
      const { clientWidth: w, clientHeight: h } = el;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = '100%';
      renderer.domElement.style.height = '100%';
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
    };
    resize();
    const sizeObserver = new ResizeObserver(resize);
    sizeObserver.observe(el);

    const pointer = { x: 0, y: 0 };
    const onPointer = (e: PointerEvent) => {
      pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
      pointer.y = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener('pointermove', onPointer, { passive: true });

    const still = reducedMotion();
    let visible = true;
    let frame = 0;
    let last = performance.now();
    let t = 0;
    const draw = () => {
      const now = performance.now();
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      t += dt;
      arcs.forEach((a, i) => {
        a.mesh.rotation.z += a.speed * dt;
        a.mesh.rotation.x = Math.sin(t * 0.4 + i) * 0.08;
      });
      group.rotation.y += (pointer.x * 0.35 - group.rotation.y) * 0.04;
      group.rotation.x += (-pointer.y * 0.25 + 0.35 - group.rotation.x) * 0.04;
      dust.rotation.y += dt * 0.02;
      renderer.render(scene, camera);
    };
    const loop = () => {
      draw();
      if (visible && !document.hidden) frame = requestAnimationFrame(loop);
    };
    const start = () => {
      cancelAnimationFrame(frame);
      last = performance.now();
      frame = requestAnimationFrame(loop);
    };

    group.rotation.x = 0.35;
    if (still) {
      arcs.forEach((a, i) => (a.mesh.rotation.z = i * 1.3));
      renderer.render(scene, camera);
    } else {
      start();
    }

    const viewObserver = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible && !still) start();
    });
    viewObserver.observe(el);
    const onVisibility = () => !document.hidden && visible && !still && start();
    document.addEventListener('visibilitychange', onVisibility);

    return () => {
      cancelAnimationFrame(frame);
      viewObserver.disconnect();
      sizeObserver.disconnect();
      window.removeEventListener('pointermove', onPointer);
      document.removeEventListener('visibilitychange', onVisibility);
      disposables.forEach((d) => d.dispose());
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, []);

  return <div ref={host} className={className} />;
}
