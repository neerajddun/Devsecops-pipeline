pipeline {

    agent any 

    tools {
        
         nodejs 'node-22'
         
          }

    environment {

        EKS_CLUSTER = "test-cluster" 
        ECR_REGISTRY = "092004973630.dkr.ecr.ap-southeast-1.amazonaws.com"
        APP_NAME = "my-repo"
        IMAGE_TAG = "v1.${BUILD_NUMBER}"
    }

    stages {

        stage('Install Dependencies') {
          steps {
                retry(3) {
                sh '''
                    npm ci \
                    --no-audit \
                    --no-fund \
                    --fetch-retries=5 \
                    --fetch-retry-mintimeout=20000 \
                    --fetch-retry-maxtimeout=120000 \
                    --maxsockets=5
                '''
                }
            }
        }

        stage('Unit Test') {
            steps { sh 'CI=true npm test -- --coverage --watchAll=false --passWithNoTests' }
        }

        stage('Build') {
            steps { sh 'npm run build' }
        }

        stage('SonarQube Scan') {
            steps {
                script {
                    def scannerHome = tool 'SonarQube'
                    withSonarQubeEnv('SonarQube') {
                        sh "${scannerHome}/bin/sonar-scanner -Dsonar.projectKey=devSecops-project -Dsonar.sources=src"
                    }
                }
            }
        }

        stage('Quality Gate') {
            steps {
                
               timeout(time: 5, unit: 'MINUTES') {
                   
                   waitForQualityGate abortPipeline: true
                }
            }
        }

        stage ('Docker Image') {

            steps {

                sh "docker build -t ${APP_NAME}:${IMAGE_TAG} ."
                sh "docker tag ${APP_NAME}:${IMAGE_TAG} ${ECR_REGISTRY}/${APP_NAME}:${IMAGE_TAG}"
                sh "docker tag ${APP_NAME}:${IMAGE_TAG} ${ECR_REGISTRY}/${APP_NAME}:latest"
            }

        }
        
        stage('OWASP Dependency Check') {
            steps {
                withCredentials([string(credentialsId: 'nvd-api-key', variable: 'NVD_KEY')]) {
                    dependencyCheck(
                        odcInstallation: 'OWASP-DC',
                        additionalArguments: '''
                            --scan .
                            --out .
                            --format ALL
                            --exclude "**/node_modules/**"
                            --nodeAuditSkipDevDependencies
                            --nodePackageSkipDevDependencies
                            --nvdApiKey $NVD_KEY
                        '''
                    )
                }

                dependencyCheckPublisher(
                    pattern: 'dependency-check-report.xml',
                    failedTotalCritical: 1,
                    unstableTotalHigh: 1
                )

                archiveArtifacts artifacts: 'dependency-check-*', allowEmptyArchive: true
            }
        }
                            
         stage('Trivy Image Scan') {
        
            steps {
        
                sh 'trivy image --exit-code 1 --severity CRITICAL --no-progress ${APP_NAME}:${IMAGE_TAG}'
        
            }
        
            post {
        
                always {
        
                    sh '''
                        trivy image --exit-code 0 --severity HIGH,CRITICAL --no-progress \
                            --format json --output trivy-report.json ${APP_NAME}:${IMAGE_TAG}
                    '''
                    archiveArtifacts artifacts: 'trivy-report.json', fingerprint: true

                    catchError(buildResult: 'UNSTABLE', stageResult: 'UNSTABLE') {
                        sh '''
                            jq -r --arg b "$BUILD_NUMBER" --arg i "$APP_NAME:$IMAGE_TAG" \
                              '.Results[]?.Vulnerabilities[]? | [$b, $i, .VulnerabilityID, .PkgName, .InstalledVersion, .FixedVersion, .Severity] | @csv' \
                              trivy-report.json > findings.csv

                            docker exec -i sentinel-db psql -U postgres -c \
                              "COPY findings(build,image,cve,package,installed,fixed,severity) FROM STDIN WITH CSV" < findings.csv
                        '''
                    }
                }
            }
        }
        
        stage ('Docker push') {

            steps {

                script {
                     
                    withCredentials([aws(accessKeyVariable: 'AWS_ACCESS_KEY_ID', credentialsId: 'aws-creds', secretKeyVariable: 'AWS_SECRET_ACCESS_KEY')]) {
                     
                     sh """

                    aws ecr get-login-password --region ap-southeast-1 | docker login --username AWS --password-stdin ${ECR_REGISTRY}
                    docker push ${ECR_REGISTRY}/${APP_NAME}:${IMAGE_TAG}   
                    docker push ${ECR_REGISTRY}/${APP_NAME}:latest
                     
                     """

                    }

                }
            }  
        }
        
        stage('Cosign Sign') {
            
            steps {
                withCredentials([
                    aws(credentialsId: 'aws-creds', accessKeyVariable: 'AWS_ACCESS_KEY_ID', secretKeyVariable: 'AWS_SECRET_ACCESS_KEY'),
                    file(credentialsId: 'cosign-key', variable: 'COSIGN_KEY'),
                    string(credentialsId: 'cosign-password', variable: 'COSIGN_PASSWORD')
                ]) {
             
                    sh '''
                        aws ecr get-login-password --region ap-southeast-1 |
                            docker login --username AWS --password-stdin "$ECR_REGISTRY"

                        DIGEST=$(aws ecr describe-images --region ap-southeast-1 \
                            --repository-name "$APP_NAME" --image-ids imageTag="$IMAGE_TAG" \
                            --query 'imageDetails[0].imageDigest' --output text)
                        IMAGE="$ECR_REGISTRY/$APP_NAME@$DIGEST"

                        cosign sign --yes --key "$COSIGN_KEY" "$IMAGE"
                        cosign verify --key cosign.pub "$IMAGE"
                    '''
                }
            }
        }


        stage('Update GitOps manifest') {
            steps {
                withCredentials([usernamePassword(credentialsId: 'github-creds', passwordVariable: 'GIT_TOKEN', usernameVariable: 'GIT_USER')]) {
                  
                sh '''
                     git config user.name "jenkins-ci"
                     git config user.email "jenkins@ci.local"
                     git pull  https://$GIT_USER:$GIT_TOKEN@github.com/neerajddun/Devsecops-pipeline.git master
                     sed -i "s|image: .*|image: $ECR_REGISTRY/$APP_NAME:$IMAGE_TAG|" k8s/deployment.yaml
                     git add k8s/deployment.yaml
                     git commit -m "Update image to $IMAGE_TAG [skip ci]"
                     git push https://$GIT_USER:$GIT_TOKEN@github.com/neerajddun/Devsecops-pipeline.git HEAD:master
                  '''
                }
            }
        } 
    } 

    post {
       always {
            catchError(buildResult: 'SUCCESS', stageResult: 'FAILURE') {
                sh '''
                    rc=0
                    curl -sS --fail-with-body --max-time 90 -X POST \
                    http://127.0.0.1:8000/api/builds/$BUILD_NUMBER/analyze \
                    -o ai-analysis.json || rc=$?
                    cat ai-analysis.json || true
                    exit $rc
                '''
            }
            archiveArtifacts artifacts: 'ai-analysis.json', allowEmptyArchive: true
            cleanWs()
        }
    }

}