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
      colors: {
        canvas: '#F4F8F6',        // 60% Clean Mint-White Canvas
        surface: '#FFFFFF',       // 60% Pure White Cards
        sage: {
          50: '#EEF6F3',          // 30% Soft Mint-Sage Surface
          100: '#DFF0EA',         // 30% Secondary Cards / Badges
          200: '#BFE0D4',
          300: '#9CCAC0',
          500: '#358972',
          700: '#128564',         // 10% Matching Emerald-Sage Green Accent
          900: '#0B4F3C',
        },
        brand: {
          green: '#10B981',       // Luminous Ambient Emerald
          deep: '#0F7659',
        },
        ink: {
          900: '#111827',
          600: '#4B5563',
          400: '#9CA3AF',
        }
      },
      fontSize: {
        'scale-sm': ['0.75rem', { lineHeight: '1.125rem' }],
        'scale-base': ['0.9375rem', { lineHeight: '1.5rem' }],
        'scale-lg': ['1.25rem', { lineHeight: '1.75rem' }],
        'scale-xl': ['1.75rem', { lineHeight: '2.25rem' }],
      },
      spacing: {
        '18': '4.5rem',
        '22': '5.5rem',
      },
      borderRadius: {
        'card': '1.5rem',
        'pill': '9999px',
      },
      boxShadow: {
        'soft': '0 10px 30px rgba(11, 79, 60, 0.05)',
        'glass': '0 14px 36px rgba(18, 133, 100, 0.14)',
        'glow': '0 8px 24px rgba(16, 185, 129, 0.28)',
      }
    },
  },
  plugins: [],
}
