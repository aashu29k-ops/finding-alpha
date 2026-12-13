/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        terminal: {
          bg: '#080b11',
          surface: '#0f141e',
          border: '#1e2738',
          accent: '#f59e0b',
          bull: '#10b981',
          bear: '#f43f5e',
          muted: '#8b9bb4',
          text: '#f1f5f9',
          gold: '#f59e0b',
        }
      },
      fontFamily: {
        mono: ['var(--font-mono)', 'IBM Plex Mono', 'ui-monospace', 'monospace'],
        sans: ['var(--font-ui)', 'IBM Plex Sans', 'system-ui', 'sans-serif'],
      }
    },
  },
  plugins: [],
}
