import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '@/views/HomeView.vue';
// import DashboardView from '@/views/DashboardView.vue';
import AboutView from '@/views/AboutView.vue';
// import RandomNameView from '@/views/RandomNameView.vue';
// import GeneratedNameView from '@/views/GeneratedNameView.vue';
import NotFound from '@/views/NotFound.vue';
import store from '@/store'; // NEW


const routes = [
  {
    path: '/',
    name: 'Home',
    component: Home
  },
  {
    path: '/home',
    name: 'Home',
    component: HomeView,
    meta: {
      title: 'Home'
    }
  },
  {
    path: '/about',
    name: 'About',
    component: AboutView,
    meta: {
      title: 'About'
    }
  },
  // {
  //   path: '/randomname',
  //   name: 'RandomName',
  //   component: RandomNameView,
  //   meta: { requiresAuth: true,
  //     title: 'Random Name'},
  // },
  // {
  //   path: "/generatedName",
  //   name: "GeneratedName",
  //   component: GeneratedNameView,
  //   meta: { requiresAuth: true, title: 'Generated Name' },
  // },
  // {
  //   path: '/dashboard',
  //   name: 'Dashboard',
  //   component: DashboardView,
  //   meta: { requiresAuth: true, title: 'Dashboard' },
  // },
  {
    path: '/:pathMatch(.*)*',
    name: 'NotFound',
    component: NotFound,
    meta: {
      title: '404'
    }
  }
]

const router = createRouter({
  history: createWebHistory(process.env.BASE_URL),
  routes,
});

router.beforeEach((to, _, next) => {
  if (to.matched.some(record => record.meta.requiresAuth)) {
    if (store.getters.isAuthenticated) {
      next();
      return;
    }
    next('/login');
  } else {
    next();
  }
});

export default router;