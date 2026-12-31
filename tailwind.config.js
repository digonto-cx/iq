/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./app/templates/**/*.html",
    "./app/static/js/**/*.js"
  ],
  theme: {
    extend: {
      fontFamily: {
        bangla: ['"Hind Siliguri"', 'sans-serif'],
        english: ['Montserrat', 'sans-serif'],
      },
      // 60:30:10 Color Palette (Inspired by Reference Clean Sage/White UI)
      colors: {
        canvas: '#F6F8F9',        // 60% Primary Light Background
        surface: '#FFFFFF',       // 60% Pure White Cards
        sage: {
          50: '#F1F6F6',          // 30% Soft Surface Tint
          100: '#E4EEEE',         // 30% Secondary Cards / Badges
          200: '#C5D8D8',
          300: '#A4C0C0',         // Reference Logo Sage Tone
          500: '#5C8587',
          700: '#27595D',         // 10% Primary Accent
          900: '#163538',
        },
        ink: {
          900: '#111827',         // Primary Headings
          600: '#4B5563',         // Body Text
          400: '#9CA3AF',         // Muted Labels
        }
      },
      // 4-Size Type Scale
      fontSize: {
        'scale-sm': ['0.75rem', { lineHeight: '1.125rem' }],   // 12px - Caption / Nav
        'scale-base': ['0.9375rem', { lineHeight: '1.5rem' }], // 15px - Body
        'scale-lg': ['1.25rem', { lineHeight: '1.75rem' }],    // 20px - Section Title
        'scale-xl': ['1.75rem', { lineHeight: '2.25rem' }],    // 28px - Hero / Greeting Name
      },
      // 8-Point Grid Helpers
      spacing: {
        '18': '4.5rem',
        '22': '5.5rem',
      },
      borderRadius: {
        'card': '1.5rem',         // 24px Modern Rounded Card
        'pill': '9999px',
      },
      boxShadow: {
        'soft': '0 8px 30px rgba(17, 24, 39, 0.04)',
        'glass': '0 12px 32px rgba(39, 89, 93, 0.08)',
      }
    },
  },
  plugins: [],
}
