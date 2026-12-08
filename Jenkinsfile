pipeline{
    agent any

    triggers {
        pollSCM('H/5 * * * *')
    }

    environment {
        DOCKERHUB_CREDS = credentials('dockerhub-creds')
        BACKEND_IMAGE = "${DOCKERHUB_CREDS_USR}/bct_project-backend"
        FRONTEND_IMAGE = "${DOCKERHUB_CREDS_USR}/bct_project-frontend"
        IMAGE_TAG = "${env.BRANCH_NAME ?: 'local'}-${env.BUILD_NUMBER}"
    }

    stages{
        stage('1. Checkout'){
            steps{
                checkout scm
            }
        }
        stage('2. Build Docker Images'){
            steps{
                sh 'docker build -t ${BACKEND_IMAGE}:${IMAGE_TAG} ./backend/backend'
                sh 'docker build --build-arg NEXT_PUBLIC_API_URL=http://localhost:8000 -t ${FRONTEND_IMAGE}:${IMAGE_TAG} ./frontend/frontend'
            }
        }
        stage('3 Run Tests'){
            parallel{
                stage('Backend Unit Tests'){
                    steps{
                        sh 'docker run --rm --volumes-from jenkins-local -w "${WORKSPACE}/backend/backend" ${BACKEND_IMAGE}:${IMAGE_TAG} sh -c "pip install -q pytest && PYTHONPATH=. pytest --ignore=tests/test_end_to_end_bilateral.py --junitxml=test-results.xml"'
                        junit 'backend/backend/test-results.xml'
                    }
                }
                stage('Frontend Lint'){
                    steps{
                        sh 'docker run --rm ${FRONTEND_IMAGE}:${IMAGE_TAG} npm run lint'
                    }
                }
            }
        }
        stage('4 Push to Docker Hub'){
            when{
                anyOf{
                    branch 'main'
                    branch 'dev'
                }
            }
            steps{
                sh 'echo "${DOCKERHUB_CREDS_PSW}" | docker login -u "${DOCKERHUB_CREDS_USR}" --password-stdin'
                sh 'docker push ${BACKEND_IMAGE}:${IMAGE_TAG}'
                sh 'docker push ${FRONTEND_IMAGE}:${IMAGE_TAG}'
            }
        }
    }
    post{
        always{
            sh 'docker logout || true'
        }
        success{
            echo 'Pipeline passed! All checks succeeded.'
        }
        failure{
            echo 'Pipeline failed! Check test reports and console output.'
        }
    }
}