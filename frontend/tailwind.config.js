/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: '#0F2942',
          hover: '#001428',
          soft: '#E5EEFF',
        },
        surface: '#F8FAFC',
      },
    },
  },
  plugins: [],
};
