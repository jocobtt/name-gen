import { createRouter, createWebHistory } from 'vue-router';

const routes = [
  { path: '/', redirect: '/home'
  },
  {
    path: '/home',
    name: 'HomeView',
    component: () => import('../views/HomeView.vue'),
    meta: {
      title: 'Home'
    }
  },
  {
    path: '/about',
    name: 'About',
    component: () => import('../views/AboutView.vue'),
    meta: {
      title: 'About'
    }
  },
  // {
  //   path: '/llm',
  //   name: 'LLMModel',
  //   component: () => import('../views/LLMModel.vue'),
  //   meta: {
  //     title: 'LLMModel'
  //   }
  // },
  {
    path: '/surprise',
    name: 'SurpriseModel',
    component: () => import('../views/SurpriseModel.vue'),
    meta: {
      title: 'SurpriseModel'
    }
  },
  // {
  //   path: '/hf',
  //   name: 'HFModel',
  //   component: () => import('../views/HFNameGen.vue'),
  //   meta: {
  //     title: 'HFModel'
  //   }
  // },
  {
    path: '/contact',
    name: 'Contact',
    component: () => import('../views/ContactView.vue'),
    meta: {
      title: 'Contact'
    }
  },
  // {
  //   path: '/markov',
  //   name: 'RandomNameView',
  //   component: () => import('../views/RandomNameView.vue'),
  //   meta: {
  //     title: 'RandomNameView'
  //   }
  // },
    // {
  //   path: '/rnn',
  //   name: 'RnnModel',
  //   component: () => import('../views/RnnModel.vue'),
  //   meta: {
  //     title: 'RnnModel'
  //   }
  // },
  {
    path: '/random_gen',
    name: 'SurpriseModel',
    component: () => import('../views/SurpriseModel.vue'),
    meta: {
      title: 'RandomNameGen'
    }
  },
  {
    path: '/:pathMatch(.*)*',
    component: () => import('../views/NotFound.vue'),
    meta: {
      title: '404'
    }
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes,
});

export default router;