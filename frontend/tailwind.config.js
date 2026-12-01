/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        canvas: '#f6f5f2',
        surface: '#ffffff',
        ink: '#181816',
        muted: '#77736b',
        faint: '#a29d94',
        hairline: '#e4e1db',
        accent: '#2f6a45',
        warn: '#8a6420',
        danger: '#9c3b32',
      },
      fontFamily: {
        sans: [
          'ui-sans-serif',
          '-apple-system',
          'BlinkMacSystemFont',
          '"Segoe UI"',
          'sans-serif',
        ],
        serif: ['Georgia', '"Times New Roman"', 'serif'],
      },
      boxShadow: {
        hair: '0 1px 0 rgba(24, 24, 22, 0.03)',
      },
    },
  },
  plugins: [],
}
