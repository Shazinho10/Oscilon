import Logo from './Logo';

export default function Hero() {
  return (
    <div className="hero">
      <Logo className="hero-mark" gradientId="g2" />
      <h1>
        What should we <em>explain</em> today?
      </h1>
      <p>
        Name a concept. Oscilon directs it, writes the animation code, reviews itself, and renders
        it with Manim — you just pick voice-over and go.
      </p>
    </div>
  );
}
