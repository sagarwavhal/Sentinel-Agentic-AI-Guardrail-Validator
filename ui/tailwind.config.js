/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        background: '#07090e',
        card: 'rgba(15, 23, 42, 0.75)',
        'card-hover': 'rgba(30, 41, 59, 0.85)',
        approve: '#10b981',
        block: '#ef4444',
        escalate: '#f59e0b',
        'accent-cyan': '#06b6d4',
        'accent-indigo': '#6366f1',
        'accent-purple': '#8b5cf6',
      },
      fontFamily: {
        sans: ['Plus Jakarta Sans', 'Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'Menlo', 'monospace'],
      },
    },
  },
  plugins: [],
}
