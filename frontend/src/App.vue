<script setup lang="ts">
import { computed } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import AppHeader from './components/AppHeader.vue'

const route = useRoute()
const isLoginPage = computed(() => route.name === 'login')
</script>

<template>
  <AppHeader v-if="!isLoginPage" />
  <main :class="{ container: !isLoginPage, 'login-layout': isLoginPage }">
    <RouterView />
  </main>
</template>

<style scoped>
main.container {
  padding-top: 20px;
  min-height: calc(100vh - 60px);
}

main.login-layout {
  min-height: 100vh;
}
</style>
