<template>
  <div class="model">
    <h1>Generate a Baby Name</h1>
    <p class="subtitle">Fill in as much or as little as you'd like — more context means better names.</p>

    <v-form @submit.prevent="generateName">

      <!-- Baby -->
      <v-card class="mb-4" variant="outlined">
        <v-card-title>Baby</v-card-title>
        <v-card-text>
          <div class="text-subtitle-2 mb-2">Gender</div>
          <v-btn-toggle v-model="form.gender" mandatory color="primary">
            <v-btn value="girl">Girl</v-btn>
            <v-btn value="boy">Boy</v-btn>
            <v-btn value="unisex">Unisex</v-btn>
          </v-btn-toggle>
        </v-card-text>
      </v-card>

      <!-- Parents -->
      <v-card class="mb-4" variant="outlined">
        <v-card-title>Parents</v-card-title>
        <v-card-text>
          <v-row>
            <v-col cols="12" sm="6">
              <v-text-field
                v-model="form.name1"
                label="Parent 1 First Name"
                variant="outlined"
                density="compact"
              />
              <v-text-field
                v-model="form.background1"
                label="Parent 1 Cultural Background"
                variant="outlined"
                density="compact"
                hint="e.g. Irish, Japanese, Nigerian"
                persistent-hint
              />
            </v-col>
            <v-col cols="12" sm="6">
              <v-text-field
                v-model="form.name2"
                label="Parent 2 First Name"
                variant="outlined"
                density="compact"
              />
              <v-text-field
                v-model="form.background2"
                label="Parent 2 Cultural Background"
                variant="outlined"
                density="compact"
                hint="e.g. Greek, Korean, Mexican"
                persistent-hint
              />
            </v-col>
          </v-row>
          <v-text-field
            class="mt-2"
            v-model="form.lastName"
            label="Baby's Last Name"
            variant="outlined"
            density="compact"
            hint="Used to check name flow and initials"
            persistent-hint
          />
        </v-card-text>
      </v-card>

      <!-- Family -->
      <v-card class="mb-4" variant="outlined">
        <v-card-title>Family</v-card-title>
        <v-card-text>
          <v-combobox
            v-model="form.siblings"
            label="Siblings' Names"
            variant="outlined"
            density="compact"
            multiple
            chips
            closable-chips
            hint="Type a name and press Enter to add"
            persistent-hint
            class="mb-4"
          />
          <v-text-field
            v-model="form.traditions"
            label="Naming Traditions"
            variant="outlined"
            density="compact"
            hint="e.g. Always have a middle name, named after grandparents, family names start with 'J'"
            persistent-hint
          />
        </v-card-text>
      </v-card>

      <!-- Style Preferences -->
      <v-card class="mb-4" variant="outlined">
        <v-card-title>Style Preferences</v-card-title>
        <v-card-text>
          <div class="text-subtitle-2 mb-1">Name Style</div>
          <div class="text-caption text-medium-emphasis mb-2">Select all that apply</div>
          <v-chip-group v-model="form.styles" multiple selected-class="text-primary" filter class="mb-4">
            <v-chip value="classic" filter>Classic</v-chip>
            <v-chip value="modern" filter>Modern</v-chip>
            <v-chip value="unique" filter>Unique</v-chip>
            <v-chip value="nature" filter>Nature-Inspired</v-chip>
            <v-chip value="international" filter>International</v-chip>
            <v-chip value="traditional" filter>Traditional</v-chip>
            <v-chip value="short_and_punchy" filter>Short & Punchy</v-chip>
            <v-chip value="elegant" filter>Elegant</v-chip>
          </v-chip-group>

          <div class="text-subtitle-2 mb-2">Name Length</div>
          <v-btn-toggle v-model="form.length" color="primary" class="mb-4">
            <v-btn value="short">Short (1–2 syllables)</v-btn>
            <v-btn value="medium">Medium (2–3 syllables)</v-btn>
            <v-btn value="long">Long / Formal</v-btn>
          </v-btn-toggle>

          <v-text-field
            v-model="form.startingLetter"
            label="Preferred Starting Letter"
            variant="outlined"
            density="compact"
            maxlength="1"
            style="max-width: 200px"
            hint="Optional"
            persistent-hint
          />
        </v-card-text>
      </v-card>

      <!-- Names to Avoid -->
      <v-card class="mb-6" variant="outlined">
        <v-card-title>Names to Avoid</v-card-title>
        <v-card-text>
          <v-combobox
            v-model="form.namesToAvoid"
            label="Names you've already ruled out"
            variant="outlined"
            density="compact"
            multiple
            chips
            closable-chips
            hint="Type a name and press Enter to add"
            persistent-hint
          />
        </v-card-text>
      </v-card>

      <!-- Shortlist -->
      <v-card v-if="likedNames.length" class="mb-6" variant="tonal" color="primary">
        <v-card-title class="text-subtitle-1">Your Shortlist</v-card-title>
        <v-card-text>
          <v-chip
            v-for="name in likedNames"
            :key="name"
            closable
            @click:close="toggleLike(name)"
            color="primary"
            class="ma-1"
          >{{ name }}</v-chip>
          <div class="text-caption text-medium-emphasis mt-2">
            These names will influence the next generation — click × to remove.
          </div>
        </v-card-text>
      </v-card>

      <div class="text-center mb-8">
        <v-btn
          color="primary"
          size="large"
          :loading="loading"
          type="submit"
        >
          Generate Name
        </v-btn>
      </div>
    </v-form>

    <!-- Error -->
    <v-alert v-if="error" type="error" class="mb-4">{{ error }}</v-alert>

    <!-- Results -->
    <Transition name="fade">
      <div v-if="candidates.length">
        <v-card
          v-for="(candidate, i) in candidates"
          :key="candidate.name"
          class="mx-auto my-4 result-card"
          max-width="600"
          :elevation="i === 0 ? 4 : 2"
        >
          <v-card-title class="pt-5 pb-1 d-flex align-center justify-center gap-3">
            <v-chip :color="i === 0 ? 'primary' : 'default'" size="small" class="mr-2">#{{ i + 1 }}</v-chip>
            <span class="text-h4">{{ candidate.name }}</span>
          </v-card-title>
          <v-card-subtitle class="text-center pb-2" v-if="candidate.nickname">
            Nickname: {{ candidate.nickname }}
          </v-card-subtitle>

          <!-- Score bar + breakdown -->
          <div class="px-6 pb-3">
            <div class="d-flex justify-space-between text-caption text-medium-emphasis mb-1">
              <span>FIT SCORE</span>
              <span>{{ Math.round(candidate.score * 100) }}%</span>
            </div>
            <v-progress-linear
              :model-value="candidate.score * 100"
              :color="i === 0 ? 'primary' : 'secondary'"
              rounded height="6" class="mb-3"
            />
            <div v-if="candidate.score_breakdown" class="score-breakdown">
              <div
                v-for="(label, key) in scoreLabels"
                :key="key"
                class="d-flex align-center mb-1"
              >
                <span class="text-caption text-medium-emphasis score-label">{{ label }}</span>
                <v-progress-linear
                  :model-value="candidate.score_breakdown[key] * 100"
                  color="grey-lighten-1"
                  rounded height="4"
                  class="flex-grow-1 mx-2"
                />
                <span class="text-caption text-medium-emphasis">
                  {{ Math.round(candidate.score_breakdown[key] * 100) }}%
                </span>
              </div>
            </div>
          </div>

          <v-divider />
          <v-card-text class="pt-4">
            <v-row>
              <v-col cols="6">
                <div class="text-caption text-medium-emphasis">ORIGIN</div>
                <div>{{ candidate.origin }}</div>
              </v-col>
              <v-col cols="6">
                <div class="text-caption text-medium-emphasis">UNIQUENESS</div>
                <v-rating
                  :model-value="candidate.uniqueness * 5"
                  readonly
                  density="compact"
                  half-increments
                  color="primary"
                />
              </v-col>
            </v-row>
            <div class="mt-3">
              <div class="text-caption text-medium-emphasis">MEANING</div>
              <div>{{ candidate.meaning }}</div>
            </div>
            <v-divider class="my-4" />
            <div>
              <div class="text-caption text-medium-emphasis">WHY THIS NAME</div>
              <div class="text-body-2 font-italic">{{ candidate.why_this_name }}</div>
            </div>
          </v-card-text>

          <v-card-actions class="justify-center pb-4">
            <v-btn
              :icon="likedNames.includes(candidate.name) ? 'mdi-heart' : 'mdi-heart-outline'"
              :color="likedNames.includes(candidate.name) ? 'red' : ''"
              @click="toggleLike(candidate.name)"
              variant="text"
            />
            <v-btn v-if="i === 0" variant="tonal" @click="generateName" :loading="loading">
              Generate Another
            </v-btn>
            <v-btn v-if="i === 0" variant="tonal" color="secondary" @click="findSimilar(candidate.name)" :loading="similarLoading">
              Find Similar Names
            </v-btn>
          </v-card-actions>
        </v-card>

        <!-- Similar Names Explorer -->
        <Transition name="fade">
          <v-card v-if="similarNames.length" class="mx-auto mt-4" max-width="600" variant="outlined">
            <v-card-title class="text-subtitle-1">
              Names similar to <strong>{{ similarQuery }}</strong>
            </v-card-title>
            <v-card-text>
              <v-chip-group column>
                <v-chip
                  v-for="n in similarNames"
                  :key="n.name + n.sex"
                  @click="exploreSimilar(n.name)"
                  color="primary"
                  variant="tonal"
                  class="ma-1"
                >
                  {{ n.name }}
                  <span class="text-caption ml-1 text-medium-emphasis">({{ n.sex === 'F' ? 'Girl' : 'Boy' }})</span>
                </v-chip>
              </v-chip-group>
              <div class="text-caption text-medium-emphasis mt-2">
                Click any name to explore similar names from it.
              </div>
            </v-card-text>
          </v-card>
        </Transition>
      </div>
    </Transition>
  </div>
</template>

<script>
import axios from "axios";

export default {
  name: "LLMModel",
  mounted() {
    const saved = localStorage.getItem("likedNames");
    if (saved) this.likedNames = JSON.parse(saved);
  },
  data() {
    return {
      loading: false,
      similarLoading: false,
      error: null,
      candidates: [],
      similarNames: [],
      similarQuery: "",
      likedNames: [],
      scoreLabels: { trend: "Trend", length: "Length", letter: "Starting Letter", style: "Style" },
      form: {
        gender: "girl",
        name1: "",
        name2: "",
        background1: "",
        background2: "",
        lastName: "",
        siblings: [],
        traditions: "",
        styles: [],
        length: null,
        startingLetter: "",
        namesToAvoid: [],
      },
    };
  },
  methods: {
    async generateName() {
      this.loading = true;
      this.error = null;
      this.candidates = [];
      this.similarNames = [];
      try {
        const payload = {
          gender: this.form.gender,
          name1: this.form.name1 || null,
          name2: this.form.name2 || null,
          background1: this.form.background1 || null,
          background2: this.form.background2 || null,
          last_name: this.form.lastName || null,
          siblings: this.form.siblings,
          traditions: this.form.traditions || null,
          styles: this.form.styles,
          length: this.form.length || null,
          starting_letter: this.form.startingLetter || null,
          names_to_avoid: this.form.namesToAvoid,
          liked_names: this.likedNames,
        };
        const response = await axios.post("/smart_generator", payload);
        if (response.data.error) {
          this.error = response.data.error;
        } else {
          this.candidates = response.data.candidates || [];
        }
      } catch (err) {
        this.error = err.message || "Something went wrong. Please try again.";
      } finally {
        this.loading = false;
      }
    },

    async findSimilar(queryName) {
      const name = typeof queryName === "string" ? queryName : this.candidates[0]?.name;
      if (!name) return;
      this.similarLoading = true;
      this.similarQuery = name;
      try {
        const sex = this.form.gender === "girl" ? "F" : this.form.gender === "boy" ? "M" : null;
        const response = await axios.post("/similar_names", {
          query_name: name,
          sex,
          top_k: 10,
        });
        this.similarNames = response.data.results || [];
      } catch (err) {
        console.error("Similar names error:", err);
      } finally {
        this.similarLoading = false;
      }
    },

    exploreSimilar(name) {
      this.findSimilar(name);
    },

    toggleLike(name) {
      const idx = this.likedNames.indexOf(name);
      if (idx === -1) {
        this.likedNames.push(name);
      } else {
        this.likedNames.splice(idx, 1);
      }
      localStorage.setItem("likedNames", JSON.stringify(this.likedNames));
    },
  },
};
</script>

<style scoped>
.model {
  max-width: 720px;
  margin: 0 auto;
  padding: 0 16px 40px;
}

h1 {
  text-align: center;
  font-size: 2rem;
  margin-bottom: 0.25rem;
}

.subtitle {
  text-align: center;
  color: #666;
  margin-bottom: 1.5rem;
}

.result-card {
  border-top: 4px solid rgb(var(--v-theme-primary));
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.4s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.score-label {
  min-width: 100px;
}

.score-breakdown {
  opacity: 0.8;
}
</style>
