//go:build !linux

package collector

func readDiskPercent(_ string) float64 {
	return 0
}
