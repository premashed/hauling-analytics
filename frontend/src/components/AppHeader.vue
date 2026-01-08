<script setup lang="ts">
import { ref, computed } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { getUser, logout, isAuthenticated } from '../services/auth'

const router = useRouter()
const menuOpen = ref(false)

const user = computed(() => getUser())
const isLoggedIn = computed(() => isAuthenticated())

function toggleMenu() {
  menuOpen.value = !menuOpen.value
}

function closeMenu() {
  menuOpen.value = false
}

async function handleLogout() {
  await logout()
  router.push('/login')
}
</script>

<template>
  <header class="header">
    <div class="header-content">
      <RouterLink to="/" class="logo" @click="closeMenu">
        Грузоперевозки
      </RouterLink>

      <!-- Desktop Navigation -->
      <nav class="nav nav-desktop">
        <RouterLink to="/" class="nav-link">Дашборд</RouterLink>
        <RouterLink to="/indicators" class="nav-link">Показатели</RouterLink>
        <RouterLink to="/analysis" class="nav-link">Анализ</RouterLink>
        <RouterLink to="/trips" class="nav-link">Рейсы</RouterLink>
        <RouterLink to="/drivers" class="nav-link">Водители</RouterLink>
        <RouterLink to="/vehicles" class="nav-link">Транспорт</RouterLink>
      </nav>

      <!-- User Info (Desktop) -->
      <div v-if="isLoggedIn" class="user-info hide-mobile">
        <span class="user-name">{{ user?.username }}</span>
        <button class="btn-logout" @click="handleLogout" title="Выйти">
          <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"></path>
            <polyline points="16 17 21 12 16 7"></polyline>
            <line x1="21" y1="12" x2="9" y2="12"></line>
          </svg>
        </button>
      </div>

      <!-- Mobile Menu Button -->
      <button
        class="menu-toggle"
        @click="toggleMenu"
        :aria-expanded="menuOpen"
        aria-label="Меню"
      >
        <span class="hamburger" :class="{ open: menuOpen }">
          <span></span>
          <span></span>
          <span></span>
        </span>
      </button>
    </div>

    <!-- Mobile Navigation -->
    <nav class="nav nav-mobile" :class="{ open: menuOpen }">
      <RouterLink to="/" class="nav-link" @click="closeMenu">
        Дашборд
      </RouterLink>
      <RouterLink to="/indicators" class="nav-link" @click="closeMenu">
        Показатели
      </RouterLink>
      <RouterLink to="/analysis" class="nav-link" @click="closeMenu">
        Анализ
      </RouterLink>
      <RouterLink to="/trips" class="nav-link" @click="closeMenu">
        Рейсы
      </RouterLink>
      <RouterLink to="/drivers" class="nav-link" @click="closeMenu">
        Водители
      </RouterLink>
      <RouterLink to="/vehicles" class="nav-link" @click="closeMenu">
        Транспорт
      </RouterLink>
      <!-- User info (mobile) -->
      <div v-if="isLoggedIn" class="mobile-user-section">
        <span class="mobile-user-name">{{ user?.username }}</span>
        <button class="nav-link logout-link" @click="handleLogout">
          Выйти
        </button>
      </div>
    </nav>
  </header>

  <!-- Mobile overlay -->
  <div
    v-if="menuOpen"
    class="overlay"
    @click="closeMenu"
  ></div>
</template>

<style scoped>
.header {
  background: white;
  box-shadow: 0 1px 3px rgba(0,0,0,0.1);
  position: sticky;
  top: 0;
  z-index: 100;
}

.header-content {
  max-width: 1400px;
  margin: 0 auto;
  padding: 0 20px;
  height: 60px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.logo {
  font-size: 20px;
  font-weight: 700;
  color: var(--primary);
  text-decoration: none;
}

/* Desktop Navigation */
.nav-desktop {
  display: flex;
  gap: 8px;
}

.nav-link {
  padding: 8px 16px;
  color: var(--text-secondary);
  text-decoration: none;
  border-radius: 4px;
  transition: all 0.2s;
  font-size: 15px;
}

.nav-link:hover {
  background: var(--bg);
  color: var(--text);
}

.nav-link.router-link-active {
  background: var(--primary);
  color: white;
}

/* Mobile Menu Toggle */
.menu-toggle {
  display: none;
  background: none;
  border: none;
  padding: 8px;
  cursor: pointer;
  width: 44px;
  height: 44px;
  align-items: center;
  justify-content: center;
}

.hamburger {
  display: flex;
  flex-direction: column;
  gap: 5px;
  width: 24px;
}

.hamburger span {
  display: block;
  height: 2px;
  background: var(--text);
  border-radius: 2px;
  transition: all 0.3s ease;
}

.hamburger.open span:nth-child(1) {
  transform: rotate(45deg) translate(5px, 5px);
}

.hamburger.open span:nth-child(2) {
  opacity: 0;
}

.hamburger.open span:nth-child(3) {
  transform: rotate(-45deg) translate(5px, -5px);
}

/* Mobile Navigation */
.nav-mobile {
  display: none;
  flex-direction: column;
  background: white;
  border-top: 1px solid var(--border);
  max-height: 0;
  overflow: hidden;
  transition: max-height 0.3s ease;
}

.nav-mobile.open {
  max-height: 300px;
}

.nav-mobile .nav-link {
  padding: 16px 20px;
  border-radius: 0;
  border-bottom: 1px solid var(--border);
}

.nav-mobile .nav-link:last-child {
  border-bottom: none;
}

.nav-mobile .nav-link.router-link-active {
  background: var(--primary-light);
  color: var(--primary);
}

/* Overlay */
.overlay {
  display: none;
  position: fixed;
  top: 60px;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.3);
  z-index: 99;
}

/* User Info */
.user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-left: 16px;
}

.user-name {
  font-size: 14px;
  color: var(--text-secondary);
}

.btn-logout {
  display: flex;
  align-items: center;
  justify-content: center;
  background: none;
  border: 1px solid var(--border);
  border-radius: 4px;
  padding: 6px;
  cursor: pointer;
  color: var(--text-secondary);
  transition: all 0.2s;
}

.btn-logout:hover {
  background: var(--error);
  border-color: var(--error);
  color: white;
}

/* Mobile user section */
.mobile-user-section {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 20px;
  border-top: 1px solid var(--border);
  background: var(--bg);
}

.mobile-user-name {
  font-size: 14px;
  color: var(--text);
}

.logout-link {
  margin-left: auto;
  color: var(--error) !important;
  background: none;
  border: none;
  cursor: pointer;
}

/* Mobile Styles */
@media (max-width: 768px) {
  .header-content {
    padding: 0 12px;
  }

  .logo {
    font-size: 18px;
  }

  .nav-desktop {
    display: none;
  }

  .user-info {
    display: none;
  }

  .menu-toggle {
    display: flex;
  }

  .nav-mobile {
    display: flex;
  }

  .overlay {
    display: block;
  }
}
</style>
