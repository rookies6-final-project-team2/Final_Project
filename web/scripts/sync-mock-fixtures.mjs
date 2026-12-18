// docs/interface/mock/api의 원본 mock 파일을 web/src/mocks/fixtures/에 바이트 그대로 복사한다
// 웹 빌드가 web/ 안의 파일만으로 끝나게 하려고 복사본을 커밋한다 (원본은 고치지 않는다)
//   npm run mock:sync            원본이 있으면 복사, 없으면(web/만 있는 환경) 아무것도 하지 않음
//   npm run mock:sync -- --check 복사본이 원본과 다르면 실패 (원본이 없으면 건너뜀)
import { copyFileSync, existsSync, readFileSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const webDir = join(dirname(fileURLToPath(import.meta.url)), '..')
const sourceDir = join(webDir, '..', 'docs', 'interface', 'mock', 'api')
const targetDir = join(webDir, 'src', 'mocks', 'fixtures')

/** 복사할 파일 (원본 이름 그대로) */
const FILES = ['sse_stream.txt']

const check = process.argv.includes('--check')
let failed = false

for (const name of FILES) {
  const source = join(sourceDir, name)
  const target = join(targetDir, name)
  const shown = relative(webDir, target)

  if (!existsSync(source)) {
    console.log(`원본이 없어 건너뜁니다: ${name}`)
    continue
  }
  const same = existsSync(target) && readFileSync(source).equals(readFileSync(target))

  if (check) {
    if (same) {
      console.log(`같음: ${shown}`)
    } else {
      console.error(`원본과 다릅니다: ${shown} (npm run mock:sync로 복사하십시오)`)
      failed = true
    }
  } else if (same) {
    console.log(`이미 같습니다: ${shown}`)
  } else {
    copyFileSync(source, target)
    console.log(`복사했습니다: ${shown}`)
  }
}

if (failed) process.exit(1)
