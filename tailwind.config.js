const typography = require('@tailwindcss/typography')

/** @type {import('tailwindcss').Config} */
module.exports = {
  darkMode: 'class',
  // Every template, and any script or Python file that holds class names.
  content: [
    './*/templates/**/*.html',
    './malaria_observer/static/js/**/*.js',
    './{core,explorer,articles,datasets,home,search,malaria_observer}/**/*.py',
  ],
  theme: {
    extend: {
      colors: {
        blood: { DEFAULT: '#8C1010', hover: '#A81414', dark: '#600B0B' },
        navy: { DEFAULT: '#152060', mid: '#1E3484', light: '#7BA8F8' },
        sage: '#1E6E42',
        ochre: '#7A4A08',
        bone: '#F5F2EC',
        ink: '#18151E',
        surface: {
          DEFAULT: '#FFFFFF',
          alt: '#F0EDE6',
          dark: '#1A1820',
          'dark-alt': '#211F28',
        },
        inkdark: '#EBE8E0',
        border: { DEFAULT: '#DDD8CE', dark: '#2A2733' },
        bgdark: '#100E13',
      },
      fontFamily: {
        serif: ['"EB Garamond"', 'serif'],
        mono: ['"IBM Plex Mono"', 'monospace'],
      },
    },
  },
  plugins: [typography],
}
