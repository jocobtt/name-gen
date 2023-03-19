<template>
<footer className="mt-4 mb-4 flex justify-center">
        <div className="max-w-sm">
          <p className="text-center text-xs">
            <i>
              This app was built using ML. Use at your own risk.
            </i>
          </p>
          <div className="mt-2 flex justify-center text-center">
            <div className="mr-1">by</div>
            <motion.div whileHover={{ y: -5 }}>
              <a href="https://www.linkedin.com/in/jacob-braswell/">
                Jacob Braswell
              </a>
            </motion.div>
            <div className="mx-1">
              {` `}&{` `}
            </div>
            <motion.div whileHover={{ y: -5 }}>
              <a href="https://www.linkedin.com/in/ztai">Isaac Tai</a>
            </motion.div>
          </div>
        </div>
      </footer>
</template>

<script>
export default {
    name: "Footer",
};
</script>

<style scoped>
.footer {
  background-color: #f8f9fa;
  border-top: 1px solid #e7e7e7;
  bottom: 0;
  height: 60px;
  left: 0;
  position: fixed;
  width: 100%;
}
</style>