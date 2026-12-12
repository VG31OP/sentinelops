package collector

import (
	"bufio"
	"context"
	"os"
	"os/exec"
	"runtime"
	"strconv"
	"strings"
	"time"

	"github.com/sentinelops/agent/internal/protocol"
)

// SystemCollector gathers host CPU, memory, disk, load, and service health metrics.
type SystemCollector struct {
	MonitoredServices []string
	prevIdle          uint64
	prevTotal         uint64
	hasPrevCPU        bool
}

// NewSystemCollector creates a collector for the given systemd service names.
func NewSystemCollector(services []string) *SystemCollector {
	return &SystemCollector{MonitoredServices: services}
}

// Collect gathers a snapshot of host metrics and monitored service states.
func (c *SystemCollector) Collect(ctx context.Context) (protocol.HostMetricsSummary, []protocol.ServiceHealthItem) {
	summary := protocol.HostMetricsSummary{
		CPUPercent:    c.readCPUPercent(),
		MemoryPercent: readMemoryPercent(),
		DiskPercent:   readDiskPercent("/"),
		Load1m:        readLoad1m(),
	}

	services := make([]protocol.ServiceHealthItem, 0, len(c.MonitoredServices))
	for _, name := range c.MonitoredServices {
		services = append(services, checkSystemdService(ctx, name))
	}
	return summary, services
}

func (c *SystemCollector) readCPUPercent() float64 {
	if runtime.GOOS != "linux" {
		return 0
	}
	data, err := os.ReadFile("/proc/stat")
	if err != nil {
		return 0
	}
	for _, line := range strings.Split(string(data), "\n") {
		if !strings.HasPrefix(line, "cpu ") {
			continue
		}
		fields := strings.Fields(line)
		if len(fields) < 5 {
			return 0
		}
		var total, idle uint64
		for i := 1; i < len(fields); i++ {
			v, _ := strconv.ParseUint(fields[i], 10, 64)
			total += v
			if i == 4 || i == 5 { // idle + iowait
				idle += v
			}
		}
		if !c.hasPrevCPU {
			c.prevTotal = total
			c.prevIdle = idle
			c.hasPrevCPU = true
			return 0
		}
		dTotal := total - c.prevTotal
		dIdle := idle - c.prevIdle
		c.prevTotal = total
		c.prevIdle = idle
		if dTotal == 0 {
			return 0
		}
		pct := (float64(dTotal-dIdle) / float64(dTotal)) * 100.0
		if pct < 0 {
			return 0
		}
		if pct > 100 {
			return 100
		}
		return pct
	}
	return 0
}

func readMemoryPercent() float64 {
	if runtime.GOOS != "linux" {
		return 0
	}
	f, err := os.Open("/proc/meminfo")
	if err != nil {
		return 0
	}
	defer f.Close()

	var memTotal, memAvailable uint64
	scanner := bufio.NewScanner(f)
	for scanner.Scan() {
		line := scanner.Text()
		fields := strings.Fields(line)
		if len(fields) < 2 {
			continue
		}
		val, _ := strconv.ParseUint(fields[1], 10, 64)
		switch fields[0] {
		case "MemTotal:":
			memTotal = val
		case "MemAvailable:":
			memAvailable = val
		}
	}
	if memTotal == 0 {
		return 0
	}
	return (float64(memTotal-memAvailable) / float64(memTotal)) * 100.0
}

func readLoad1m() float64 {
	if runtime.GOOS != "linux" {
		return 0
	}
	data, err := os.ReadFile("/proc/loadavg")
	if err != nil {
		return 0
	}
	fields := strings.Fields(string(data))
	if len(fields) == 0 {
		return 0
	}
	v, err := strconv.ParseFloat(fields[0], 64)
	if err != nil || v < 0 {
		return 0
	}
	return v
}

func checkSystemdService(ctx context.Context, unit string) protocol.ServiceHealthItem {
	if runtime.GOOS != "linux" {
		return protocol.ServiceHealthItem{Name: unit, Status: "unknown", Healthy: true}
	}
	cctx, cancel := context.WithTimeout(ctx, 3*time.Second)
	defer cancel()
	out, err := exec.CommandContext(cctx, "systemctl", "is-active", unit).Output()
	state := strings.TrimSpace(string(out))
	if state == "" {
		state = "inactive"
	}
	return protocol.ServiceHealthItem{
		Name:    unit,
		Status:  state,
		Healthy: err == nil && state == "active",
	}
}
